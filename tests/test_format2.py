import copy
import io
import unittest
from docx import Document
from export_word import save_docx
from notify import build_payload
from render import render, validate
from test_digest import fixture


def v2_fixture():
    data = fixture()
    data['format'] = 2
    data['period'] = 'weekly'
    data['highlights'] = ['美股周五大跌，标普 500 进入调整区间', 'I-99 本周日起改单车道', 'CS2 新版 Cobblestone 上线']
    for index, block in enumerate(data['sections']):
        block['items'][0].update(
            title=f'第{index}板块的测试标题',
            summary='谁在何时做了什么，具体数字是多少。',
            why_it_matters='对读者的直接影响写在这里。',
            next='12 月 10 日公布下一步决定',
            source='测试来源',
            url=f'https://example.org/v2/{index}',
            published_at='2026-09-14T08:00:00-04:00')
    return data


class Format2Tests(unittest.TestCase):
    def test_html_shows_title_impact_next_and_highlights(self):
        page = render(v2_fixture())
        for text in ['本周要点', '美股周五大跌', '<h3>第0板块的测试标题</h3>', '为什么重要', '接下来', '测试来源 · 9月14日']:
            self.assertIn(text, page)

    def test_next_step_is_optional(self):
        data = v2_fixture(); del data['sections'][0]['items'][0]['next']
        validate(data)
        self.assertEqual(render(data).count('<b>接下来</b>'), 6)

    def test_missing_title_or_impact_is_rejected(self):
        for key in ['title', 'why_it_matters']:
            data = v2_fixture(); del data['sections'][3]['items'][0][key]
            with self.assertRaises(ValueError): validate(data)

    def test_highlights_count_and_length(self):
        for points in [['只有一条要点内容'], ['短'] * 3, ['要点' * 40] * 3, None]:
            data = v2_fixture(); data['highlights'] = points
            with self.assertRaises(ValueError): validate(data)

    def test_title_cannot_simply_repeat_summary(self):
        data = v2_fixture(); item = data['sections'][0]['items'][0]
        item['title'] = item['summary']
        with self.assertRaisesRegex(ValueError, 'repeat'): validate(data)

    def test_source_is_outlet_name_only(self):
        for bad in ['AP · 2026-11-20 21:30:16+00:00', 'BIS（UTC-05:00，仅标日期）', 'A' * 41]:
            data = v2_fixture(); data['sections'][0]['items'][0]['source'] = bad
            with self.assertRaises(ValueError): validate(data)
        data = v2_fixture(); data['sections'][0]['items'][0]['source'] = 'Associated Press'
        validate(data)

    def test_word_contains_new_fields(self):
        buffer = io.BytesIO(); save_docx(v2_fixture(), buffer)
        text = '\n'.join(p.text for p in Document(io.BytesIO(buffer.getvalue())).paragraphs)
        for t in ['本周要点', '第6板块的测试标题', '为什么重要：对读者', '接下来：12 月']:
            self.assertIn(t, text)

    def test_wechat_push_carries_the_headline(self):
        payload = build_payload(v2_fixture(), 'https://example.github.io/news/', 'u', 't')
        summary = payload['data']['summary']['value']
        self.assertLessEqual(len(summary), 20)
        self.assertTrue(summary.startswith('美股周五大跌'))
        self.assertIn('I-99 本周日起改单车道', payload['data']['remark']['value'])

    def test_unknown_format_rejected(self):
        data = v2_fixture(); data['format'] = 3
        with self.assertRaises(ValueError): validate(data)


if __name__ == '__main__': unittest.main()
