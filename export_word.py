"""Create the downloadable Word edition from the same verified digest JSON."""
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor
from render import is_v2, source_label, validate


def labelled(doc, label, text):
    para = doc.add_paragraph()
    para.paragraph_format.keep_with_next = True
    para.paragraph_format.space_after = Pt(2)
    tag = para.add_run(label); tag.bold = True; tag.font.color.rgb = RGBColor(0x00, 0x6D, 0x70)
    para.add_run(text)
    return para


def add_source_link(paragraph, label, url):
    link = OxmlElement('w:hyperlink')
    link.set(qn('r:id'), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
    run = OxmlElement('w:r')
    props = OxmlElement('w:rPr')
    color = OxmlElement('w:color'); color.set(qn('w:val'), '006D70'); props.append(color)
    underline = OxmlElement('w:u'); underline.set(qn('w:val'), 'single'); props.append(underline)
    run.append(props)
    text = OxmlElement('w:t'); text.text = label; run.append(text)
    link.append(run); paragraph._p.append(link)


def save_docx(data, path):
    day, total = validate(data)
    title = '每周新闻简报' if data.get('period') == 'weekly' else '每日新闻简报'
    window = '7天' if data.get('period') == 'weekly' else '24小时'
    doc = Document()
    for border in doc.styles.element.xpath('.//w:pBdr'):
        border.getparent().remove(border)
    for border in doc.element.xpath('.//w:pBdr'):
        border.getparent().remove(border)
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(1.8)
    section.left_margin = section.right_margin = Cm(2)
    for name, size in [('Normal', 11), ('Title', 24), ('Heading 1', 15), ('Subtitle', 10)]:
        style = doc.styles[name]
        style.font.name = 'Arial'
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Microsoft YaHei')
        style.paragraph_format.line_spacing = 1.2
    doc.styles['Normal'].paragraph_format.space_after = Pt(5)
    doc.styles['Heading 1'].paragraph_format.space_before = Pt(14)
    doc.styles['Heading 1'].paragraph_format.space_after = Pt(6)
    doc.add_paragraph(title, 'Title')
    doc.add_paragraph(f'{day.isoformat()}  纽约日期  共 {total} 条精选', 'Subtitle')
    doc.add_paragraph(f'本简报汇集生成前{window}内筛选的新闻。外语报道以中文简要译述，点击来源可阅读原始报道。')
    v2 = is_v2(data)
    if v2:
        doc.add_heading('本周要点', level=1)
        for point in data['highlights']:
            doc.add_paragraph(point, 'List Number')
    for block in data['sections']:
        doc.add_heading(block['name'], level=1)
        for item in block['items']:
            if v2:
                head = doc.add_paragraph()
                head.paragraph_format.keep_with_next = True
                head.paragraph_format.space_after = Pt(2)
                run = head.add_run(item['title']); run.bold = True; run.font.size = Pt(12)
            summary = doc.add_paragraph(item['summary'])
            summary.paragraph_format.keep_with_next = True
            summary.paragraph_format.keep_together = True
            if v2:
                labelled(doc, '为什么重要：', item['why_it_matters'])
                if item.get('next'):
                    labelled(doc, '接下来：', item['next'])
            source = doc.add_paragraph()
            source.paragraph_format.space_after = Pt(10)
            source.paragraph_format.keep_together = True
            add_source_link(source, source_label(data, item) + ' 阅读原文', item['url'])
        if block.get('note'):
            doc.add_paragraph(block['note'])
    doc.add_paragraph('概要由 AI 根据所列来源整理，详情以原文为准。')
    footer = section.footer.paragraphs[0]
    footer.add_run(title + '  ' + day.isoformat() + '   第 ')
    field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)
    footer.add_run(' 页')
    for run in footer.runs: run.font.size = Pt(9)
    doc.core_properties.title = title + ' ' + day.isoformat()
    doc.core_properties.author = ''
    doc.core_properties.last_modified_by = ''
    doc.core_properties.subject = '中文概要与原始信源链接'
    doc.save(path)

