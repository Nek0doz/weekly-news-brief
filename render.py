"""Validate source-backed digest JSON and render escaped, static HTML."""
import argparse
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

LEGACY_SECTIONS = ['世界新闻', '中国新闻', '深圳新闻', 'CS2 游戏资讯']
SECTIONS = ['世界新闻', '美国新闻', '宾夕法尼亚州新闻', 'State College 新闻', '中国新闻', '深圳新闻', 'CS2 游戏资讯']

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
    if value is None and not required:
        return
    if not isinstance(value, str) or not low <= len(value.strip()) <= high:
        shown = value.strip()[:24] if isinstance(value, str) else repr(value)
        raise ValueError(f'Invalid {key} ({len(value.strip()) if isinstance(value, str) else 0} chars, needs {low}-{high}): {shown}')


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
    for point in points:
        if not isinstance(point, str) or not 8 <= len(point.strip()) <= 60:
            raise ValueError('Each highlight needs 8-60 characters')


def published_label(item):
    """Human-readable source date such as 11月20日, kept in the source's own time zone."""
    stamp = item['published_at']
    day = date.fromisoformat(stamp[:10])
    return f'{day.month}月{day.day}日'


def source_label(data, item):
    if is_v2(data):
        return item['source'] + ' · ' + published_label(item)
    return item['source']


def validate(data):
    day = date.fromisoformat(data['date'])
    v2 = is_v2(data)
    if data.get('format', 1) not in (1, 2):
        raise ValueError('format must be 1 or 2')
    if v2:
        validate_highlights(data)
    generated = datetime.fromisoformat(data['generated_at'])
    if generated.tzinfo is None:
        raise ValueError('generated_at must include timezone')
    hours, maximum_items = limits(data)
    names = [s['name'] for s in data['sections']]
    legacy_archive = day <= date(2026, 9, 16) and names == LEGACY_SECTIONS
    if names != SECTIONS and not legacy_archive:
        raise ValueError('Exactly seven ordered sections are required')
    seen = set()
    total = 0
    for section in data['sections']:
        items = section['items']
        if not isinstance(items, list) or len(items) > maximum_items:
            raise ValueError(f'At most {maximum_items} items per section')
        if not items and not section.get('note'):
            raise ValueError('Empty sections need an explanatory note')
        for item in items:
            limits_v = [('summary', 200), ('source', 40)] if v2 else [('summary', 220), ('source', 80)]
            for key, maximum in limits_v:
                if not isinstance(item.get(key), str) or not 1 <= len(item[key].strip()) <= maximum:
                    raise ValueError(f'Invalid {key}')
            if v2:
                try:
                    validate_v2_item(item)
                except ValueError as exc:
                    raise ValueError(f'{section["name"]} / {item.get("url", "")}: {exc}') from None
            u = urlsplit(item['url'])
            if u.scheme != 'https' or not u.netloc or u.username or u.password:
                raise ValueError('Use HTTPS source links without credentials')
            canonical = u._replace(fragment='').geturl()
            if canonical in seen:
                raise ValueError('Duplicate source link')
            seen.add(canonical)
            stamp = item['published_at']
            if len(stamp) == 10:
                # A source exposing only the date must not acquire an invented clock time.
                offset = item.get('published_timezone', '')
                if not offset:
                    raise ValueError('Date-only sources need a source timezone offset')
                midnight = datetime.fromisoformat(stamp + 'T00:00:00' + offset)
                if midnight.tzinfo is None:
                    raise ValueError('Date-only sources need a source timezone offset')
                local_today = generated.astimezone(midnight.tzinfo).date()
                # Exclude the ambiguous boundary date rather than invent a clock time.
                earliest = (generated - timedelta(hours=hours)).astimezone(midnight.tzinfo).date() + timedelta(days=1)
                if not earliest <= midnight.date() <= local_today:
                    raise ValueError('Date-only source is outside the source-local publication window')
            else:
                published = datetime.fromisoformat(stamp)
                if published.tzinfo is None or not generated - timedelta(hours=hours) <= published <= generated:
                    raise ValueError(f'Source publication must be within the preceding {hours} hours')
            total += 1
    if not total:
        raise ValueError('No verified articles: do not publish an empty digest')
    return day, total


def render(data):
    day, count = validate(data)
    weekly = data.get('period') == 'weekly'
    title = '每周新闻' if weekly else '每日新闻'
    eyebrow = 'WEEKLY NEWS BRIEF' if weekly else 'DAILY NEWS BRIEF'
    edition = '周报' if weekly else '日报'
    window = '7 天' if weekly else '24 小时'
    esc = html.escape
    sections = []
    def article(i):
        link = ('<a href="' + esc(i['url'], quote=True) + '" target="_blank" rel="noopener noreferrer">'
                + esc(source_label(data, i)) + ' · 阅读原文 ↗</a>')
        if not is_v2(data):
            return '<article><p>' + esc(i['summary']) + '</p>' + link + '</article>'
        nxt = ('<p class="meta"><b>接下来</b>' + esc(i['next']) + '</p>') if i.get('next') else ''
        return ('<article><h3>' + esc(i['title']) + '</h3><p>' + esc(i['summary']) + '</p>'
                + '<p class="meta why"><b>为什么重要</b>' + esc(i['why_it_matters']) + '</p>'
                + nxt + link + '</article>')

    for section in data['sections']:
        articles = ''.join(article(i) for i in section['items'])
        note = '<p class="note">' + esc(section['note']) + '</p>' if section.get('note') else ''
        sections.append('<section><h2>' + esc(section['name']) + '</h2>' + articles + note + '</section>')
    highlights = ''
    if is_v2(data):
        highlights = ('<aside class="top"><h2>本周要点</h2><ol>'
                      + ''.join('<li>' + esc(p) + '</li>' for p in data['highlights']) + '</ol></aside>')
    page = ('''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>''' + title + ' · ' + day.isoformat() + '''</title>
<style>
:root{color-scheme:light}*{box-sizing:border-box}body{margin:0;background:#f6f4ef;color:#182a32;font-family:system-ui,"Microsoft YaHei",sans-serif;line-height:1.8}
main{max-width:760px;margin:auto;padding:42px 22px}header{border-bottom:2px solid #182a32;padding-bottom:24px}
.eyebrow{font-size:12px;letter-spacing:3px;color:#617078}h1{font-size:36px;line-height:1.3;margin:12px 0}header p,footer,.note{color:#617078;font-size:13px}
section{padding-top:24px}h2{font-size:20px;margin:0 0 12px}article{background:white;padding:18px 22px;margin:10px 0;border:1px solid #e5e6e1;border-radius:10px}
article p{margin:0 0 10px;font-size:16px}a{color:#006d70;text-decoration:none;font-size:13px}a:hover{text-decoration:underline}footer{margin-top:32px;padding-top:16px;border-top:1px solid #ddd}
article h3{font-size:17px;line-height:1.5;margin:0 0 6px}.meta{margin:0 0 8px!important;font-size:14.5px!important;color:#34474f}
.meta b{display:inline-block;font-size:12px;font-weight:600;color:#006d70;background:#e6f2f1;border-radius:4px;padding:0 6px;margin-right:8px}
.top{background:#182a32;color:#f6f4ef;border-radius:10px;padding:18px 22px 10px;margin-top:24px}.top h2{color:#f6f4ef;font-size:17px}.top ol{margin:0;padding-left:22px}.top li{margin-bottom:8px}
.download{display:inline-block;background:#006d70;color:white;padding:9px 16px;border-radius:6px;font-size:15px}
@media(max-width:480px){main{padding:26px 16px}h1{font-size:30px}article{padding:16px}}
</style><main><header><div class="eyebrow">''' + eyebrow + '''</div><h1>''' + title + '''</h1><p>'''
    + day.isoformat() + ' · 纽约日期 · ' + str(count) + ' 条精选</p><a class="download" href="'
    + day.isoformat() + '.docx" download>下载 Word ' + edition + '</a><p>可保存、编辑或转发。若微信内无法下载，请用浏览器打开此页。</p></header>' + highlights + ''.join(sections) + '''
<footer>概要由 AI 根据所列来源整理；详情以原文为准。<br>覆盖生成前 ''' + window + '''，未更新的板块不以旧闻填充。</footer></main></html>''')
    return page


def main():
    from export_word import save_docx
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-dir', default='digests')
    parser.add_argument('--output-dir', default='site')
    args = parser.parse_args()
    files = sorted(Path(args.input_dir).glob('????-??-??.json'))
    if not files:
        raise ValueError('No daily digest has been supplied')
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for path in files:
        data = json.loads(path.read_text(encoding='utf-8'))
        if path.stem != data['date']:
            raise ValueError('Filename must equal digest date')
        page = render(data)
        save_docx(data, out / (path.stem + '.docx'))
        (out / (path.stem + '.html')).write_text(page, encoding='utf-8')
    (out / 'index.html').write_text(page, encoding='utf-8')
    (out / '.nojekyll').touch()
    print('Validated and rendered', len(files), 'daily digest(s)')


if __name__ == '__main__':
    main()
