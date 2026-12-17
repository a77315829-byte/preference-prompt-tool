"""Verify the two presentation documents and render contact sheets for review."""
from pathlib import Path
import hashlib
import json
import re
import sys
from urllib.parse import unquote

import pdfplumber
from pypdf import PdfReader
from PIL import Image, ImageOps, ImageDraw

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
receipts=[]
for kind,count in [('weekly',4),('overview',5)]:
    qa=ROOT/'tmp/pdfs/briefs-20261118'/kind
    record=json.loads((qa/'build.json').read_text(encoding='utf-8'))
    path=ROOT/record['output']; source=ROOT/record['source']
    text=source.read_text(encoding='utf-8')
    pdf=PdfReader(path); pages=[p.extract_text() for p in pdf.pages]
    assert len(pages)==count
    assert hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256']
    assert hashlib.sha256((ROOT/'output/pdf/Revealed_진행현황_주간보고서_v0.11.pdf').read_bytes()).hexdigest()==record['weekly_report_sha256_unchanged']
    for rel in record['copies']:
        assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==record['sha256']
    if kind=='weekly':
        assert all(s in pages[0] for s in ['11/13~11/19','11/20~11/26','보고서 2쪽','보고서 3쪽','동률'])
        for i in range(1,13): assert f'Q{i}.' in pages[(i-1)//4+1]
        assert all(s in pages[1] for s in ['17/18','28개','40개','Codex'])
        assert all(s in pages[2] for s in ['1,440','1,438','137','16개','bf30c15'])
        assert all(s in pages[3] for s in ['154쪽','79개','77개','19.4초'])
    else:
        for n,title in enumerate(['개발 배경 및 목표','시스템 주요 기능 및 특징','시스템 아키텍처','개발 및 운영 환경','기대효과 및 활용방안']):
            assert title in pages[n]
        assert 'http.server' in pages[2] and 'FastAPI' not in pages[2]
        assert all(s in pages[4] for s in ['17/18','40/40','동률','측정하지 않았습니다'])
    boundary=[]
    with pdfplumber.open(path) as doc:
        for n,p in enumerate(doc.pages,1):
            for c in p.chars:
                if c['x0']<-.1 or c['x1']>p.width+.1 or c['top']<-.1 or c['bottom']>p.height+.1:
                    boundary.append([n,c['text']])
    assert not boundary,boundary[:10]
    missing=[]
    for target in re.findall(r'\]\(([^)]+)\)',text):
        if '://' not in target and not (source.parent/unquote(target.split('#')[0])).resolve().exists():
            missing.append(target)
    assert not missing,missing
    images=sorted(qa.glob('page-*.png'))
    assert len(images)==count
    for start in range(0,count,4):
        sheet=Image.new('RGB',(1800,2600),'#e6ebf1'); draw=ImageDraw.Draw(sheet)
        for j,p in enumerate(images[start:start+4]):
            im=ImageOps.contain(Image.open(p).convert('RGB'),(884,1250))
            x=(j%2)*900+8; y=(j//2)*1300+30
            sheet.paste(im,(x,y)); draw.text((x,y-20),f'{kind} page {start+j+1}',fill='black')
        sheet.save(qa/f'contact-{start//4+1}.jpg',quality=94)
    receipts.append({**record,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
                     'pages_and_figures_verified':True,'within_page_bounds':True,'copy_hashes_match':True,
                     'local_source_links_valid':True,'rendered_pages':len(images),
                     'visual_review':'completed' if '--visual-reviewed' in sys.argv else 'pending'})
result={'date':'2026-11-18','documents':receipts,'paid_model_api_calls':0,
        'new_product_or_model_validation':False,'original_weekly_pdf_preserved':True}
(HERE/'brief-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'documents':len(receipts),'pages':[r['pages'] for r in receipts],
                  'visual_review':[r['visual_review'] for r in receipts]}))
