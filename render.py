"""Validate source-backed digest JSON and render escaped, static HTML."""
import argparse
import html
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

LEGACY_SECTIONS = ['世界新闻', '中国新闻', '深圳新闻', 'CS2 游戏资讯']
SECTIONS = ['世界新闻', '美国新闻', '宾夕法尼亚州新闻', 'State College 新闻', '中国新闻', '深圳新闻', 'CS2 游戏资讯']
SHORT_NAMES = dict(zip(SECTIONS, ['世界', '美国', '宾州', 'State College', '中国', '深圳', 'CS2']))
DATE = r'\d{4}-\d{2}-\d{2}'
TIME = r'\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?'
OFFSET = r'[+-](?:0\d|1\d|2[0-3]):[0-5]\d'


def limits(data):
    period = data.get('period', 'daily')
    if period not in ('daily', 'weekly'):
        raise ValueError('period must be daily or weekly')
    return (168, 8) if period == 'weekly' else (24, 3)


def is_v2(data):
    """Format 2 adds a headline, impact and next step to every item, plus weekly highlights."""
    return data.get('format') == 2


def text_field(obj, key, low, high, required=True):
    value = obj.get(key)
    if key not in obj and not required:
        return
    length = len(value.strip()) if isinstance(value, str) else 0
    if not low <= length <= high:
        raise ValueError(f'Invalid {key} ({length} chars, needs {low}-{high})')


def validate_v2_item(item):
    text_field(item, 'title', 4, 36)
    text_field(item, 'why_it_matters', 6, 100)
    text_field(item, 'next', 4, 70, required=False)
    if item['title'].strip() == item['summary'].strip():
        raise ValueError('title must not just repeat the summary')
    if re.search(r'\d{4}-\d{2}-\d{2}|UTC|仅标日期', item['source']):
        raise ValueError('source must be the outlet name only; the date is added from published_at')


def validate_highlights(data):
    points = data.get('highlights')
    if not isinstance(points, list) or not 3 <= len(points) <= 5:
        raise ValueError('Format 2 needs 3-5 highlights')
    for index, point in enumerate(points, 1):
        if not isinstance(point, str) or not 8 <= len(point.strip()) <= 60:
            raise ValueError(f'highlights #{index} needs 8-60 characters')
    if len({point.strip() for point in points}) != len(points):
        raise ValueError('Duplicate highlights')


def published_label(item):
    """Human-readable source date such as 11月20日, kept in the source's own time zone."""
    stamp = item['published_at']
    day = date.fromisoformat(stamp[:10])
    return f'{day.month}月{day.day}日'


def source_label(data, item):
    if is_v2(data):
        return item['source'] + ' · ' + published_label(item)
    return item['source']


def timestamp(value, field):
    # fromisoformat alone accepts e.g. week dates and normalizes invalid offset minutes.
    pattern = rf'{DATE}T{TIME}(?:Z|{OFFSET})'
    if isinstance(value, str) and re.fullmatch(pattern, value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError(f'{field} must be a valid ISO timestamp with timezone')


def check_publication(item, generated, hours):
    stamp = item.get('published_at')
    start = generated - timedelta(hours=hours)
    if isinstance(stamp, str) and re.fullmatch(DATE, stamp):
        offset = item.get('published_timezone')
        if not isinstance(offset, str) or not re.fullmatch(OFFSET, offset):
            raise ValueError('Date-only published_at needs published_timezone in ±HH:MM')
        midnight = timestamp(stamp + 'T00:00:00' + offset, 'published_at')
        # Exclude the ambiguous boundary date rather than invent a publication time.
        first_day = start.astimezone(midnight.tzinfo).date()
        today = generated.astimezone(midnight.tzinfo).date()
        if not first_day < midnight.date() <= today:
            raise ValueError('Date-only published_at is outside the source-local publication window')
    elif not start <= timestamp(stamp, 'published_at') <= generated:
        raise ValueError(f'published_at must be within the preceding {hours} hours')


def source_key(url):
    """Ignore tracking parameters for comparisons only. Preserve the original link in exports."""
    error = 'Invalid url: use an HTTPS source link without credentials'
    if not isinstance(url, str) or re.search(r'[\s\\\x00-\x1f\x7f]', url):
        raise ValueError(error)
    try:
        parts = urlsplit(url)
        port = parts.port  # Raises for malformed and out-of-range ports.
    except ValueError:
        raise ValueError(error) from None
    if (parts.scheme != 'https' or not parts.hostname or parts.username is not None
            or parts.netloc.endswith(':') or port == 0):
        raise ValueError(error)
    query = tuple(part for part in parts.query.split('&')
                  if part and not re.match(r'(?i)(?:utm_[^=]*|fbclid|gclid)(?:=|$)', part))
    return parts.hostname, port or 443, parts.path or '/', query


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('Digest must be a JSON object')
    version = data.get('format', 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError('format must be 1 or 2')
    v2 = is_v2(data)
    if v2:
        if data.get('period') != 'weekly':
            raise ValueError('Format 2 requires period weekly')
        validate_highlights(data)
    elif 'highlights' in data:
        raise ValueError('highlights require format 2')
    generated = timestamp(data.get('generated_at'), 'generated_at')
    day = generated.astimezone(ZoneInfo('America/New_York')).date()
    if data.get('date') != day.isoformat():
        raise ValueError(f'date must match generated_at in New York ({day.isoformat()})')
    hours, maximum_items = limits(data)
    sections = data.get('sections')
    if not isinstance(sections, list) or not all(isinstance(s, dict) for s in sections):
        raise ValueError('sections must be an array of objects')
    names = [s.get('name') for s in sections]
    legacy_archive = not v2 and day <= date(2026, 9, 16) and names == LEGACY_SECTIONS
    if names != SECTIONS and not legacy_archive:
        raise ValueError('Exactly seven ordered sections are required: ' + ', '.join(SECTIONS))
    seen = {}
    for section in sections:
        name = section['name']
        items = section.get('items')
        if not isinstance(items, list) or len(items) > maximum_items:
            raise ValueError(f'{name}: items must be an array with at most {maximum_items} entries')
        note = section.get('note')
        if (not items or 'note' in section) and (not isinstance(note, str) or not note.strip()):
            raise ValueError(f'{name}: provide a non-empty explanatory note')
        for index, item in enumerate(items, 1):
            location = f'{name} #{index}'
            if not isinstance(item, dict):
                raise ValueError(f'{location}: item must be an object')
            context = location
            try:
                key = source_key(item.get('url'))
                context += f' / {item["url"]}'
                if key in seen:
                    raise ValueError(f'Duplicate source link (already in {seen[key]})')
                text_field(item, 'summary', 1, 200 if v2 else 220)
                text_field(item, 'source', 1, 40 if v2 else 80)
                if v2:
                    validate_v2_item(item)
                elif any(key in item for key in ('title', 'why_it_matters', 'next')):
                    raise ValueError('title, why_it_matters and next require format 2')
                check_publication(item, generated, hours)
            except ValueError as exc:
                raise ValueError(f'{context}: {exc}') from None
            seen[key] = location
    if not seen:
        raise ValueError('No verified articles: do not publish an empty digest')
    return day, len(seen)


def page(title, body):
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{title}</title>
<link rel="stylesheet" href="brief.css">
<script defer src="brief.js"></script>
</head>
<body id="top">{body}</body>
</html>"""


def masthead(title, english, links):
    return f"""<header>
      <div class="brand"><div lang="en">{english}</div><h1>{title}</h1></div>
      <nav aria-label="简报">{links}</nav>
    </header>"""


def download(day):
    return f'<a class="download" href="{day}.docx" download><span aria-hidden="true">↓</span> 下载 Word</a>'


def article(data, item, anchor):
    esc = html.escape
    link = (f'<a class="source" href="{esc(item["url"])}" target="_blank" rel="noopener noreferrer">'
            f'{esc(source_label(data, item))} · 阅读原文 ↗</a>')
    summary = f'<p>{esc(item["summary"])}</p>'
    if not is_v2(data):
        return f'<article id="{anchor}">{summary}{link}</article>'
    next_step = f'<p class="meta"><b>接下来</b>{esc(item["next"])}</p>' if item.get('next') else ''
    return f"""<article id="{anchor}"><details open>
      <summary><h3>{esc(item['title'])}</h3></summary>
      {summary}
      <p class="meta"><b>为什么重要</b>{esc(item['why_it_matters'])}</p>
      {next_step}{link}
    </details></article>"""


def render(data, previous=None, following=None):
    day, count = validate(data)
    weekly = data.get('period') == 'weekly'
    title = '每周新闻简报' if weekly else '每日新闻简报'
    window = '7 天' if weekly else '24 小时'
    links = '<a href="archive.html">往期简报</a>' + download(day)
    header = masthead(title, 'WEEKLY NEWS BRIEF' if weekly else 'DAILY NEWS BRIEF', links)
    directory, sections = [], []
    for number, section in enumerate(data['sections'], 1):
        name = section['name']
        items = section['items']
        directory.append(
            f'<a href="#section-{number}" aria-label="{name}，{len(items)} 条">'
            f'<span class="full">{name}</span><span class="short">{SHORT_NAMES[name]}</span>'
            f'<small>{len(items)}</small></a>')
        articles = ''.join(article(data, item, f'story-{number}-{j}') for j, item in enumerate(items, 1))
        note = f'<p class="note">{html.escape(section["note"])}</p>' if section.get('note') else ''
        sections.append(f'<section id="section-{number}"><div class="section-title"><h2>{name}</h2>'
                        f'<a href="#top">回到顶部 ↑</a></div>{articles}{note}</section>')
    highlights = toggle = ''
    if is_v2(data):
        points = ''.join(f'<li>{html.escape(point)}</li>' for point in data['highlights'])
        highlights = f'<aside class="highlights"><h2>本周要点</h2><ol>{points}</ol></aside>'
        toggle = '<button id="compact" type="button" hidden>只看标题</button>'
    older = f'<a rel="prev" href="{previous}.html">← 上一期</a>' if previous else ''
    newer = f'<a rel="next" href="{following}.html">下一期 →</a>' if following else ''
    latest = '<a href="index.html">最新一期</a>' if following else ''
    return page(f'{title} · {day}', f"""{header}
    <div class="dateline"><span><time datetime="{day}">{day}</time> 纽约日期　{count} 条精选</span>
      {toggle}</div>
    <main>
      <nav class="directory" aria-label="本期目录">
        <strong>本期目录</strong>{''.join(directory)}{latest}
      </nav>
      <div class="stories">{highlights}{''.join(sections)}
        <nav class="paging" aria-label="切换期数">{older}<a href="archive.html">全部简报</a>{newer}</nav>
        <footer>覆盖生成前 {window}。概要由 AI 根据所列来源整理，详情以原文为准。<br>
        若微信内无法下载 Word，请用浏览器打开此页。</footer>
      </div>
    </main>""")


def archive_entry(data):
    day = data['date']
    edition = '周报' if data.get('period') == 'weekly' else '日报'
    stories = []
    for i, section in enumerate(data['sections'], 1):
        for j, item in enumerate(section['items'], 1):
            title = item['title'] if is_v2(data) else item['summary']
            terms = [section['name'], item['source']]
            if is_v2(data):
                terms.extend([item['summary'], item['why_it_matters'], item.get('next', '')])
            stories.append(f'<li data-terms="{html.escape(" ".join(terms))}">'
                           f'<a href="{day}.html#story-{i}-{j}">{html.escape(title)}</a></li>')
    leads = (data['highlights'] if is_v2(data) else
             [next(item['summary'] for section in data['sections'] for item in section['items'])])
    previews = ''.join(f'<a class="lead" href="{day}.html"{" hidden" if i else ""}>{html.escape(text)}</a>'
                       for i, text in enumerate(leads))
    return f"""<article class="issue">
      <div><h2><a href="{day}.html">{day}</a></h2><span>{edition} · {len(stories)} 条</span>
      {download(day)}</div>
      {previews}
      <ul hidden>{''.join(stories)}</ul>
    </article>"""


def archive(digests):
    header = masthead('往期简报', 'NEWS ARCHIVE', '<a href="index.html">← 最新一期</a>')
    return page('往期简报', f"""{header}
    <main class="archive">
      <input type="search" id="search" aria-label="搜索往期简报" placeholder="搜索标题、正文、来源或日期" hidden>
      <p role="status">共 {len(digests)} 期</p>
      {''.join(archive_entry(data) for data in reversed(digests))}
    </main>""")


def load_digests(directory):
    files = sorted(directory.glob('*.json'))
    if not files:
        raise ValueError('No digest has been supplied')
    digests = []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            day, _ = validate(data)
            if path.stem != day.isoformat():
                raise ValueError('Filename must equal digest date')
        except ValueError as exc:
            raise ValueError(f'{path}: {exc}') from None
        digests.append(data)
    return digests


def build(digests, out):
    from export_word import save_docx
    out.mkdir(parents=True, exist_ok=True)
    for asset in ('brief.css', 'brief.js'):
        (out / asset).write_bytes((Path(__file__).parent / 'assets' / asset).read_bytes())
    for i, data in enumerate(digests):
        previous = digests[i - 1]['date'] if i else None
        following = digests[i + 1]['date'] if i + 1 < len(digests) else None
        issue = render(data, previous, following)
        save_docx(data, out / (data['date'] + '.docx'))
        (out / (data['date'] + '.html')).write_text(issue, encoding='utf-8')
    (out / 'index.html').write_text(issue, encoding='utf-8')
    (out / 'archive.html').write_text(archive(digests), encoding='utf-8')
    (out / '.nojekyll').touch()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-dir', type=Path, default=Path('digests'))
    parser.add_argument('--output-dir', type=Path, default=Path('site'))
    parser.add_argument('--check', action='store_true', help='Only validate input files')
    args = parser.parse_args()
    try:
        digests = load_digests(args.input_dir)
    except ValueError as exc:
        parser.error(str(exc))
    if not args.check:
        build(digests, args.output_dir)
    print('Validated' if args.check else 'Validated and rendered', len(digests), 'digest(s)')


if __name__ == '__main__':
    main()
