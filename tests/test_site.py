import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from render import LEGACY_SECTIONS, archive, build, load_digests, render
from test_digest import fixture
from test_format2 import v2_fixture


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.directory / 'site'
        old = fixture()
        old['sections'] = [s for s in old['sections'] if s['name'] in LEGACY_SECTIONS]
        current = v2_fixture()
        current.update(date='2026-09-17', generated_at='2026-09-17T08:00:00-04:00')
        current['sections'][0].update(items=[], note='本周没有重要更新。')
        for data in (current, old):
            path = self.directory / (data['date'] + '.json')
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

    def test_build_and_navigate_between_editions(self):
        build(load_digests(self.directory), self.out)
        old = (self.out / '2026-09-16.html').read_text(encoding='utf-8')
        new = (self.out / '2026-09-17.html').read_text(encoding='utf-8')
        self.assertEqual((self.out / 'index.html').read_text(encoding='utf-8'), new)
        self.assertIn('rel="next" href="2026-09-17.html"', old)
        self.assertIn('rel="prev" href="2026-09-16.html"', new)
        self.assertNotIn('rel="next"', new)
        self.assertNotIn('rel="prev"', old)
        self.assertNotIn('id="compact"', old)
        self.assertIn('id="compact"', new)
        self.assertIn('本周没有重要更新。', new)
        self.assertEqual(new.count('<details open>'), 6)
        for page, count in [(old, 4), (new, 7)]:
            anchors = re.findall(r'href="#(section-\d+)"', page)
            self.assertEqual(len(anchors), count)
            for anchor in anchors:
                self.assertIn(f'id="{anchor}"', page)
            self.assertIn('href="archive.html"', page)
        for asset in ('brief.js', 'brief.css'):
            self.assertTrue((self.out / asset).stat().st_size)

    def test_archive_links_to_each_article_and_word_file(self):
        build(load_digests(self.directory), self.out)
        listing = (self.out / 'archive.html').read_text(encoding='utf-8')
        self.assertLess(listing.index('2026-09-17.html'), listing.index('2026-09-16.html'))
        self.assertIn('周报 · 6 条', listing)
        self.assertIn('日报 · 4 条', listing)
        links = re.findall(r'href="([\d-]+\.html)#(story-[\d-]+)"', listing)
        self.assertEqual(len(set(links)), 10)
        for path, anchor in links:
            self.assertIn(f'id="{anchor}"', (self.out / path).read_text(encoding='utf-8'))
        for day in ('2026-09-16', '2026-09-17'):
            self.assertIn(f'href="{day}.docx" download', listing)
            self.assertTrue((self.out / f'{day}.docx').exists())

    def test_escapes_headlines_and_search_attributes(self):
        data = v2_fixture()
        raw = '标题"><img src=x onerror=alert(1)>'
        data['sections'][0]['items'][0].update(title=raw, summary=raw + '概要')
        data['highlights'][0] = raw
        for page in (render(data), archive([data])):
            self.assertNotIn('<img', page)
            self.assertIn('&quot;&gt;&lt;img', page)

    def test_check_only_and_failed_build_write_nothing(self):
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / 'render.py'),
                   '--input-dir', str(self.directory), '--output-dir', str(self.out)]
        subprocess.run([*command, '--check'], check=True, capture_output=True)
        self.assertFalse(self.out.exists())
        (self.directory / 'typo.json').write_text(json.dumps(fixture()), encoding='utf-8')
        result = subprocess.run(command, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'typo.json', result.stderr)
        self.assertFalse(self.out.exists())
