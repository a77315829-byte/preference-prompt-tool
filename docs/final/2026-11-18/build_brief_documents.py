"""Render the requested weekly script or project introduction using bundled tools.

No application imports, model calls, dependencies or prior PDF mutations.
"""
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape
import argparse
import hashlib
import json
import re
import shutil

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
GITHUB = 'https://github.com/a77315829-byte/preference-prompt-tool/blob/bf30c15bf37148bdb18c6d61a7aadaa3ba65412f/'
JOBS = {
    'weekly': {
        'source': 'docs/weekly_reports/2026-11-20/speaker-notes-v0.11.md',
        'name': 'Revealed_주간보고_발표대본_v0.11',
        'title': 'Revealed 주간보고 발표 대본 v0.11',
        'footer': '2026.11.20 발표 | 보고서 v0.11 기준 | 안내 쪽 번호는 주간보고서 기준',
        'pages': 4,
    },
    'overview': {
        'source': 'docs/final/2026-11-18/project-overview-v1.0.md',
        'name': 'Revealed_프로젝트소개_최종목표_v1.0',
        'title': 'Revealed 프로젝트 소개 및 최종 목표 v1.0',
        'footer': 'Revealed | 프로젝트 소개 v1.0 | 2026.11.18 기준',
        'pages': 5,
    },
}
pdfmetrics.registerFont(TTFont('Malgun', 'C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('MalgunBold', 'C:/Windows/Fonts/malgunbd.ttf'))
pdfmetrics.registerFontFamily('Malgun', normal='Malgun', bold='MalgunBold')
INK = colors.HexColor('#23334b')
ACCENT = colors.HexColor('#385c88')
MUTED = colors.HexColor('#637187')
WIDTH = A4[0] - 84
STYLES = {
    'body': ParagraphStyle('body', fontName='Malgun', fontSize=10.3, leading=15.7,
                           textColor=INK, spaceAfter=7, wordWrap='CJK'),
    'h1': ParagraphStyle('h1', fontName='MalgunBold', fontSize=20, leading=27,
                         textColor=INK, spaceAfter=12, keepWithNext=True, wordWrap='CJK'),
    'h2': ParagraphStyle('h2', fontName='MalgunBold', fontSize=12.2, leading=18.2,
                         textColor=ACCENT, spaceBefore=9, spaceAfter=6, keepWithNext=True, wordWrap='CJK'),
    'h3': ParagraphStyle('h3', fontName='MalgunBold', fontSize=11.2, leading=16.5,
                         textColor=ACCENT, spaceBefore=7, spaceAfter=5, keepWithNext=True, wordWrap='CJK'),
    'small': ParagraphStyle('small', fontName='Malgun', fontSize=9, leading=13.5,
                            textColor=MUTED, spaceAfter=8, wordWrap='CJK'),
    'bullet': ParagraphStyle('bullet', fontName='Malgun', fontSize=10.2, leading=15.3,
                             leftIndent=10, firstLineIndent=-8, spaceAfter=5, wordWrap='CJK', textColor=INK),
    'cell': ParagraphStyle('cell', fontName='Malgun', fontSize=9.1, leading=13.6,
                           textColor=INK, wordWrap='CJK', alignment=TA_LEFT),
    'th': ParagraphStyle('th', fontName='MalgunBold', fontSize=9.4, leading=14,
                         textColor=colors.white, wordWrap='CJK'),
}


def inline(text, source):
    links = []
    def link(match):
        label, target = match.groups()
        if '://' not in target:
            local = (source.parent / target).resolve()
            assert local.is_relative_to(ROOT) and local.exists(), target
            target = GITHUB + quote(local.relative_to(ROOT).as_posix(), safe='/')
        links.append(f'<link href="{escape(target)}" color="#385c88"><u>{escape(label)}</u></link>')
        return f'LINKTOKEN{len(links)-1}END'
    text = re.sub(r'\[([^]]+)\]\(([^)]+)\)', link, text)
    text = escape(text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    for i, value in enumerate(links):
        text = text.replace(f'LINKTOKEN{i}END', value)
    return text


def architecture():
    d = Drawing(WIDTH, 210)
    def box(x, y, w, h, lines, fill='#eff4fa'):
        d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=colors.HexColor(fill),
                   strokeColor=colors.HexColor('#b7c8dc'), strokeWidth=.7))
        for i, label in enumerate(lines):
            d.add(String(x+w/2, y+h/2+(len(lines)-1)*6.2-i*12.4-3,
                         label, fontName='Malgun', fontSize=8.5, textAnchor='middle', fillColor=INK))
    def arrow(x1,y1,x2,y2,dashed=False):
        d.add(Line(x1,y1,x2,y2,strokeColor=ACCENT,strokeWidth=.9,strokeDashArray=[3,2] if dashed else None))
        if abs(x1-x2)<.1:
            d.add(Polygon([x2-3,y2+5,x2,y2,x2+3,y2+5],fillColor=ACCENT,strokeColor=ACCENT))
    box(171,177,170,28,['React 웹 화면'])
    arrow(256,177,256,162)
    box(60,131,391,31,['Python JSON API', '로그인·소유권·입력 검사'])
    arrow(133,131,133,114); arrow(378,131,378,114)
    box(14,73,237,41,['명시적 조건 확인·지침 조립','요약 조건 모듈 · 코딩 지침 모듈'])
    box(266,73,237,41,['예시 비교·선호 추정','service / engine · domains YAML'])
    arrow(60,143,6,143); d.add(Line(6,143,6,20,strokeColor=ACCENT,strokeWidth=.9))
    d.add(Line(6,20,14,20,strokeColor=ACCENT,strokeWidth=.9))
    arrow(318,73,318,48); arrow(436,73,436,48,True)
    box(14,0,207,43,['SQLite','계정·지침·팀·인수인계·첨부'])
    box(233,0,124,48,['모델 응답','파일 캐시'])
    box(370,0,133,48,['선택적 외부 LLM','LiteLLM · GEPA'],'#f4effb')
    return d


def make_table(lines, source):
    rows = [[c.strip() for c in line.strip().strip('|').split('|')] for line in lines]
    rows = [row for row in rows if not all(re.fullmatch(r'[:\- ]+', c) for c in row)]
    n = len(rows[0])
    widths = [WIDTH*.25, WIDTH*.75] if n==2 else [WIDTH*.21, WIDTH*.35, WIDTH*.44]
    data = [[Paragraph(inline(c, source), STYLES['th' if i==0 else 'cell']) for c in row]
            for i,row in enumerate(rows)]
    table = Table(data, colWidths=widths, hAlign='LEFT', repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),ACCENT),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#f1f5fa'),colors.white]),
        ('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),6),
        ('BOTTOMPADDING',(0,0),(-1,-1),6),('LEFTPADDING',(0,0),(-1,-1),7),
        ('RIGHTPADDING',(0,0),(-1,-1),7),
        ('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#d5dfeb')),
    ]))
    return table


def story(source):
    lines=source.read_text(encoding='utf-8').splitlines()
    out=[]; i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        if line=='<!-- pagebreak -->': out.append(PageBreak()); i+=1; continue
        if line=='```mermaid':
            while i<len(lines) and lines[i].strip()!='```': i+=1
            out.extend([architecture(),Spacer(1,9)]); i+=1; continue
        if line.startswith('|'):
            table=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                table.append(lines[i]); i+=1
            out.extend([make_table(table,source),Spacer(1,7)]); continue
        style='body'
        for mark,name in [('### ','h3'),('## ','h2'),('# ','h1')]:
            if line.startswith(mark): line=line[len(mark):]; style=name; break
        if line.startswith('- '): line='• '+line[2:]; style='bullet'
        if line.startswith('**열어 볼 곳:') or line.startswith('**발표자 참고:'):
            style='small'
        out.append(Paragraph(inline(line,source),STYLES[style])); i+=1
    return out


def main(kind):
    job=JOBS[kind]; source=ROOT/job['source']; output=ROOT/'output/pdf'/f"{job['name']}.pdf"
    report=ROOT/'output/pdf/Revealed_진행현황_주간보고서_v0.11.pdf'
    prior=hashlib.sha256(report.read_bytes()).hexdigest()
    def footer(canvas, doc):
        canvas.saveState(); canvas.setStrokeColor(colors.HexColor('#d4deea'))
        canvas.line(42,35,A4[0]-42,35)
        canvas.setFont('Malgun',7.2); canvas.setFillColor(MUTED)
        canvas.drawString(42,23,job['footer'])
        canvas.drawRightString(A4[0]-42,23,str(doc.page)); canvas.restoreState()
    SimpleDocTemplate(str(output),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=38,bottomMargin=46,
                      title=job['title'],author='윤정우 · 고차원').build(story(source),onFirstPage=footer,onLaterPages=footer)
    pages=len(PdfReader(output).pages)
    assert pages==job['pages'], (kind,pages,job['pages'])
    copies=[]
    for folder in ['outputs/Revealed_최종제출_준비본_2026-11-18','outputs/Revealed_설계서_v1.2_WBS_v3.3']:
        target=ROOT/folder/output.name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(output,target); copies.append(target.relative_to(ROOT).as_posix())
    assert hashlib.sha256(report.read_bytes()).hexdigest()==prior
    receipt={'kind':kind,'source':job['source'],'output':output.relative_to(ROOT).as_posix(),
             'pages':pages,'copies':copies,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
             'weekly_report_sha256_unchanged':prior,'paid_model_api_calls':0,'visual_review':'pending'}
    qa=ROOT/'tmp/pdfs/briefs-20261118'/kind; qa.mkdir(parents=True,exist_ok=True)
    (qa/'build.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(receipt,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('kind',choices=JOBS)
    main(parser.parse_args().kind)
