import unittest

from render import render, validate
from test_format2 import v2_fixture


class ValidationTests(unittest.TestCase):
    def test_missing_format_cannot_silently_hide_titles_or_highlights(self):
        data = v2_fixture()
        del data['format']
        with self.assertRaisesRegex(ValueError, 'highlights require format 2'):
            validate(data)
        del data['highlights']
        with self.assertRaisesRegex(ValueError, 'title.*format 2'):
            validate(data)

    def test_publication_date_is_the_new_york_day(self):
        for date, generated, next_day in [
            ('2026-07-01', '2026-07-02T03:59:59Z', '2026-07-02T04:00:00Z'),
            ('2026-12-01', '2026-12-02T04:59:59Z', '2026-12-02T05:00:00Z'),
        ]:
            data = v2_fixture()
            data.update(date=date, generated_at=generated)
            for section in data['sections']:
                section['items'][0]['published_at'] = generated
            self.assertEqual(validate(data)[0].isoformat(), date)
            data['generated_at'] = next_day
            with self.assertRaisesRegex(ValueError, 'New York'):
                validate(data)

    def test_invalid_digest_structure(self):
        for field, value in [('format', True), ('format', 2.0), ('period', 'daily'),
                             ('generated_at', '2026-09-16T09:00:00'), ('sections', [None])]:
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                validate(dict(v2_fixture(), **{field: value}))
        data = v2_fixture()
        del data['period']
        with self.assertRaisesRegex(ValueError, 'period'):
            validate(data)
        data = v2_fixture()
        data['highlights'][1] = data['highlights'][0] + ' '
        with self.assertRaisesRegex(ValueError, 'Duplicate highlights'):
            validate(data)

    def test_invalid_section_contents(self):
        for entries, message in [({}, 'items'), ({'items': [None]}, '#1'),
                                 ({'items': [], 'note': '  '}, 'note'), ({'items': [], 'note': 1}, 'note')]:
            data = v2_fixture()
            data['sections'][0] = dict(name='世界新闻', **entries)
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, f'世界新闻.*{message}'):
                validate(data)

    def test_missing_fields_identify_the_article(self):
        for key in ('summary', 'title', 'source', 'why_it_matters', 'url', 'published_at'):
            data = v2_fixture()
            del data['sections'][3]['items'][0][key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f'State College 新闻 #1.*{key}'):
                validate(data)

    def test_rejects_invalid_dates_and_offsets(self):
        for stamp, offset, field in [
            ('2026-09-31', '+08:00', 'published_at'),
            ('2026-09-14T09:00:00+01:60', None, 'published_at'),
            ('2026-09-14', '+07:60', 'published_timezone'),
            ('2026-09-14', 8, 'published_timezone'),
        ]:
            data = v2_fixture()
            data['sections'][1]['items'][0].update(published_at=stamp, published_timezone=offset)
            with self.subTest(stamp=stamp), self.assertRaisesRegex(ValueError, f'美国新闻 #1.*{field}'):
                validate(data)

    def test_rejects_malformed_urls_without_echoing_credentials(self):
        for url in ['https://@example.org', 'https://account:secret@example.org',
                    'https://:443/news', 'https://example.org:65536', 'https://[bad',
                    'https://example.org/a\nb', 'https://exa mple.org/', 'https://example.org\\link', None]:
            data = v2_fixture()
            data['sections'][0]['items'][0]['url'] = url
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, '世界新闻 #1.*url') as error:
                validate(data)
            self.assertNotIn('secret', str(error.exception))

    def test_tracking_variants_are_duplicates_but_article_ids_are_significant(self):
        data = v2_fixture()
        data['sections'][0]['items'][0]['url'] = 'https://EXAMPLE.org:443/story?id=42&utm_source=feed'
        other = data['sections'][1]['items'][0]
        other['url'] = 'https://example.org/story?fbclid=123&id=42#news'
        with self.assertRaisesRegex(ValueError, '美国新闻 #1.*Duplicate source link.*世界新闻 #1'):
            validate(data)
        other['url'] = 'https://example.org/story?id=43'
        self.assertIn('https://EXAMPLE.org:443/story?id=42&amp;utm_source=feed', render(data))
