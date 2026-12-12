"""Send one WeChat template notification; never print credentials or raw HTTP errors."""
import io
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta
from http.client import HTTPException
from pathlib import Path
from zoneinfo import ZoneInfo
from render import validate


def latest_digest():
    path = max(Path('digests').glob('????-??-??.json'), default=None)
    if path is None:
        raise ValueError('No digest available')
    return path


def is_new_issue(before):
    """Compare against the whole push, not just the last commit or run attempt."""
    if subprocess.run(['git', 'merge-base', '--is-ancestor', before, 'HEAD']).returncode:
        return False  # Unknown history, e.g. a force push. Publish without notifying.
    # A corrected or restored issue already has history before this push.
    prior = subprocess.check_output(
        ['git', 'log', '-1', '--format=%H', before, '--', latest_digest().as_posix()])
    return not prior


def request_json(url, payload=None):
    raw = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data=raw, headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except (OSError, HTTPException, ValueError):
        # Request URLs contain access tokens. Never include exception strings.
        raise RuntimeError('Request failed; delivery may be uncertain. Check WeChat before retrying.') from None


def shorten(text, limit):
    text = text.strip()
    return text if len(text) <= limit else text[:limit - 1] + '…'


def build_payload(data, page_base, openid, template_id):
    day, total = validate(data)
    edition = '周报' if data.get('period') == 'weekly' else '日报'
    summary = f'{len(data["sections"])} 个新闻板块，共 {total} 条精选'
    remark = f'点击直接下载 Word {edition}；若微信拦截，请在浏览器中打开'
    if data.get('format') == 2:
        # Template keyword values may be capped at 20 characters, so the headline is shortened
        # and the full top-three list goes into the remark field.
        summary = shorten(data['highlights'][0], 20)
        remark = '；'.join(shorten(p, 28) for p in data['highlights'][:3]) + f'（共 {total} 条，点击下载 Word {edition}）'
    return {
        'touser': openid,
        'template_id': template_id,
        'url': page_base.rstrip('/') + '/' + day.isoformat() + '.docx',
        'data': {
            'date': {'value': day.isoformat()},
            'summary': {'value': summary},
            'remark': {'value': remark},
        },
    }


def check_freshness(data):
    now = datetime.now(ZoneInfo('America/New_York'))
    generated = datetime.fromisoformat(data['generated_at'])
    if data['date'] != now.date().isoformat() or not timedelta(0) <= now - generated <= timedelta(hours=6):
        raise ValueError('Refusing to send an old or future digest')


def wait_for_pages(word_url, day):
    """Only the public, read-only Pages requests are safe to retry."""
    page = urllib.parse.urlsplit(word_url)
    if (page.scheme != 'https' or not page.hostname or not page.hostname.endswith('.github.io')
            or page.username is not None or page.query or page.fragment):
        raise ValueError('PAGES_URL must be the HTTPS GitHub Pages address')
    html_url = word_url.removesuffix('.docx') + '.html'
    for delay in (0, 3, 6, 12):
        if delay:
            time.sleep(delay)
        try:
            with urllib.request.urlopen(html_url, timeout=10) as response:
                if (day + '.docx').encode() not in response.read():
                    continue
            with urllib.request.urlopen(word_url, timeout=10) as response:
                with zipfile.ZipFile(io.BytesIO(response.read())) as doc:
                    if day.encode() in doc.read('word/document.xml'):
                        return
        except (OSError, HTTPException, zipfile.BadZipFile, KeyError):
            continue
    raise RuntimeError('Published HTML or Word document is not ready. No notification sent.')


def main():
    required = ['WECHAT_APP_ID', 'WECHAT_APP_SECRET', 'WECHAT_OPEN_ID', 'WECHAT_TEMPLATE_ID', 'PAGES_URL']
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise ValueError('Missing settings: ' + ', '.join(missing))
    data = json.loads(latest_digest().read_text(encoding='utf-8'))
    check_freshness(data)
    payload = build_payload(data, os.environ['PAGES_URL'], os.environ['WECHAT_OPEN_ID'], os.environ['WECHAT_TEMPLATE_ID'])
    wait_for_pages(payload['url'], data['date'])
    check_freshness(data)
    params = urllib.parse.urlencode({'grant_type': 'client_credential', 'appid': os.environ['WECHAT_APP_ID'], 'secret': os.environ['WECHAT_APP_SECRET']})
    result = request_json('https://api.weixin.qq.com/cgi-bin/token?' + params)
    if not result.get('access_token'):
        raise RuntimeError('WeChat authorization failed; error code ' + str(result.get('errcode', 'unknown')))
    endpoint = 'https://api.weixin.qq.com/cgi-bin/message/template/send?' + urllib.parse.urlencode({'access_token': result['access_token']})
    result = request_json(endpoint, payload)
    if result.get('errcode') != 0:
        raise RuntimeError('WeChat rejected notification; error code ' + str(result.get('errcode', 'unknown')))
    print('WeChat accepted the notification. Confirm receipt on the phone for the first test.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Only our explicitly safe messages reach logs.
        if isinstance(exc, (ValueError, RuntimeError)):
            print(str(exc), file=sys.stderr)
        else:
            print('Notification failed: ' + type(exc).__name__, file=sys.stderr)
        sys.exit(1)
