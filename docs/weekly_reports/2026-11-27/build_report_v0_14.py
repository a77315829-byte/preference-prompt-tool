"""Build the Nov 27 course report using the original local course template."""
import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REPORT_DAY = date(2026, 11, 27)
assert REPORT_DAY.weekday() == 4
def period(start, end):
    return f'{start:%m/%d} ~ {end:%m/%d}'

ACTUAL = period(REPORT_DAY - timedelta(days=7), REPORT_DAY - timedelta(days=1))
PLAN = period(REPORT_DAY, REPORT_DAY + timedelta(days=6))
sys.path.insert(0, str(HERE.parent / '2026-11-13'))
import build_report_v0_4 as layout

OUT = ROOT / 'output/pdf/Revealed_진행현황_주간보고서_v0.14.pdf'
REPO = 'https://github.com/a77315829-byte/preference-prompt-tool'
PUBLISHED = '636a766f717f398951fb5e693d0e29b97ea95585'
GRAY, MUTED, TEAL = layout.GRAY, layout.MUTED, layout.TEAL


def link(label, url):
    return f'<link href="{url}" color="#164E8A"><u>{label}</u></link>'


class Page(layout.ReportPage):
    def footer(self, number, backup=False, old_number=None):
        self.text(f'Revealed  |  {REPORT_DAY:%Y.%m.%d}(금) 보고  |  실적 {ACTUAL}  |  차주 계획 {PLAN}',
                  34, 520, 620, 8, MUTED, maxh=13)
        self.text(f'v0.14    {number}', 650, 518, 96, 9, MUTED, align=2, maxh=15)


def cover():
    page = PdfReader(layout.TEMPLATE).pages[0]
    p = Page()
    p.text('선호 기반 프롬프트 자동 생성 도구', 35, 192, 463, 20, '#FFFFFF', True, maxh=32)
    p.text('팀 Revealed  ·  윤정우 · 고차원', 35, 228, 465, 14, '#FFFFFF', maxh=24)
    p.text(f'{REPORT_DAY:%Y.%m.%d}(금) 보고  |  12주차  |  v0.14', 35, 379, 710, 15, bold=True, maxh=25)
    p.text(f'금주 실적 {ACTUAL}   |   차주 계획 {PLAN}', 35, 412, 710, 13, MUTED, maxh=22)
    p.text('본 보고 1~3쪽  ·  기능 범위와 검증 근거 4~8쪽',
           35, 443, 710, 10.5, MUTED, maxh=18)
    page.merge_page(p.finish())
    return page


def wbs():
    p = Page()
    p.header('1. 프로젝트 일정 - WBS', '15주 학기 계획  |  실적 11주차 · 보고 12주차  |  WBS v3.4 · 회의록 작업 반영', 2)
    tasks = json.loads((ROOT / 'docs/wbs/2026-11-18/wbs-v3.4.json').read_text(encoding='utf-8'))['tasks']
    active = {'1.2', '2.1', '2.2', '2.3', '3.1', '3.3', '3.4', '4.1', '4.2', '5.2'}
    phases = {'1':'분석', '2':'설계', '3':'구현', '4':'검증', '5':'정리'}
    gx, cw, top, rh = 345, 401/15, 151, 19
    p.rect(34, 111, 712, 40, GRAY)
    for x,w,label in [(34,35,'단계'),(69,31,'ID'),(100,202,'작업·산출물'),(302,43,'담당*')]:
        p.text(label,x+2,122,w-4,9.2,'#FFFFFF',True,maxh=17,align=1)
    p.rect(gx+11*cw,111,cw,40,'#B54A2F')
    for i, day in enumerate(layout.WEEKS):
        p.text(f'{i+1}주',gx+i*cw,116,cw,8.9,'#FFFFFF',True,maxh=15,align=1)
        p.text(day.strftime('%m/%d'),gx+i*cw,135,cw,7.5,'#FFFFFF',maxh=12,align=1)
    for i, t in enumerate(tasks):
        y = top+i*rh
        p.rect(34,y,712,rh,'#F1F4F5' if i%2 else '#FFFFFF')
        p.rect(gx+11*cw,y,cw,rh,'#FFF0D9')
        p.text(phases[t['group']],36,y+4,31,8.1,maxh=13,align=1)
        p.text(t['id'],71,y+4,27,8.4,maxh=13,align=1)
        p.text(t['name'],104,y+4,194,8.7,maxh=13)
        p.text('윤정우' if t['group'] in ('2','3') else '공동',304,y+4,39,8.1,maxh=13,align=1)
        start,end = date.fromisoformat(t['start']),date.fromisoformat(t['end'])
        for j,day in enumerate(layout.WEEKS):
            if start <= day+timedelta(days=6) and end >= day:
                p.rect(gx+j*cw+3,y+5,cw-6,9,'#E5EAEE','#8A9EAD')
        if t['id'] in active:
            p.rect(gx+10*cw+5,y+6,cw-10,7,TEAL)
        p.line(34,y+rh,746,y+rh,'#DCE1E3',.5)
    for x in [34,69,100,302]+[gx+i*cw for i in range(16)]:
        p.line(x,top,x,top+len(tasks)*rh,'#DAE1E4',.5)
    for x,col,txt in [(35,'#E5EAEE','학기 계획'),(180,TEAL,'이번 주 확인한 활동'),(408,'#FFF0D9','11/27 보고 위치')]:
        p.rect(x,468,14,9,col,'#8A9EAD')
        p.text(txt,x+20,464,190,9.6,maxh=17)
    p.note('*담당은 기존 팀 계획 기준. 색 표시는 이번 주 활동을 뜻한다. 3.1은 요약 조건, 3.3은 원문 보관, 3.4는 팀 공유, 4.2는 권한·동작 확인이다.',485)
    return p.finish()


def weekly():
    p = Page()
    p.header('2. 프로젝트 진행현황', '', 3)
    for x,txt,col in [(34,f'금주 실적 ({ACTUAL})','#808080'),(390,f'차주 계획 ({PLAN})',GRAY)]:
        p.rect(x,84,356,32,col)
        p.text(txt,x+9,89,338,13,'#FFFFFF',True,maxh=21,align=1)
    for x in (34,335,390,691,746):
        p.line(x,116,x,400,'#C7CDD0',.7)
    for x in (34,390,746):
        p.line(x,400,x,494,'#C7CDD0',.7)
    achieved = [
        ('팀 기준으로 회의록 보관','분량·표현을 불러와 원문과 출처를 팀에 저장한다.<br/>같은 회의를 다시 열어도 문단 번호가 유지된다.'),
        ('필수 문장을 넣은 프롬프트','원문에서 꼭 남길 문장을 고른다. 완전 발췌와<br/>분량이 충돌하면 처리 방법을 고른 뒤 복사한다.'),
        ('붙여넣은 요약의 근거 확인','요약의 [근거 2]를 누르면 2번 원문 문단과<br/>등록한 출처 링크가 열린다. 없는 번호도 구별한다.'),
        ('두 계정 확인과 설계 반영','작성자와 팀원이 같은 문단을 다시 여는지 점검했다.<br/>저장 범위·접근 권한을 UC와 WBS에 연결했다.'),
    ]
    planned = [
        ('새 한국어 회의록 대조','결정·담당자·기한이 빠지거나 근거가 다른 경우를<br/>표시해 기능 오류와 요약 내용 오류를 구분한다.','~11/30'),
        ('앞 문맥이 필요한 사례 점검','‘그 안건’처럼 앞 문단이 필요한 요약을 준비해<br/>원문 확인만으로 판단되는지 검토한다.','~12/01'),
        ('팀 기준 개정 범위 결정','이번 회의만의 예외와 지속할 변경을 구분하고<br/>변경 사유·버전 표시가 필요한 범위를 정한다.','~12/02'),
        ('인수인계 시연과 제출 확인','팀원 PC에서 원문 저장부터 근거 확인까지 시연하고<br/>최종 제출 목록·발표 화면을 점검한다.','~12/03'),
    ]
    for x,items in [(34,[(a,b,ACTUAL.replace(' ~ ', '<br/>~')) for a,b in achieved]),(390,planned)]:
        for i,(title,body,day) in enumerate(items):
            y = 124+i*68
            p.rect(x+9,y+6,3.5,3.5,'#111111')
            p.text(title,x+19,y,277,11.5,bold=True,maxh=19)
            p.text(body,x+19,y+22,277,10,maxh=34)
            p.text(day,x+304,y+15,48,8.8,maxh=27,align=1)
    for x,title in [(34,'주요 이슈 및 의사결정 사항'),(390,'프로젝트 요청 사항')]:
        p.rect(x,400,356,30,'#EEEEEE')
        p.text(title,x+8,406,340,11.7,bold=True,maxh=20,align=1)
    for y in (400,430,494):
        p.line(34,y,746,y,'#C7CDD0',1.5 if y==494 else .7)
    return p.finish()


def scope():
    p = Page()
    p.header('[Backup] 회의록 한 건을 사용하는 순서', '팀 회의록에서 외부 AI 요청을 준비하고, 돌아온 답을 원문에서 확인한다.', 4)
    p.table(['구분','화면에서 하는 일','확인할 점'], [
        ["1 · 회의 준비","요약 팀에서 새 회의록을 열고 제목·원문·필요한 경우 출처 URL을 저장한다.","합의된 분량·표현을 불러온다. 미합의 항목과 이번 회의의 초점은 담당자가 정한다."],
        ["2 · 필수 내용 선택","“민지가 배포를 맡는다” 등 꼭 남길 원문 문장을 골라 요청을 만든다.","필수 세 문장을 두 문장 안에 그대로 넣을 수 없으면 분량 변경 등 처리 방법을 선택한다."],
        ["3 · 요약 가져오기","원문 문단 번호가 붙은 요청을 복사해 사용할 AI에 전달하고, 답을 다시 붙인다.","각 문장 뒤에 [근거 2] 같은 번호를 요청한다. 요약을 팀에 저장하는 단계는 별도다."],
        ["4 · 인수인계","다른 팀원이 저장한 요약의 번호를 눌러 해당 문단을 읽고 등록한 출처를 연다.","문단은 저장 당시 사본이다. 번호가 실제 주장을 뒷받침하는지는 원문을 읽고 판단한다."],
    ], [137, 295, 280], y=112, heights=[68]*4, size=11)
    p.note('두 팀원은 같은 회의의 같은 번호를 본다. 새 회의록에서는 원문과 필수 문장을 새로 정한다.', 473)
    return p.finish()


def experiment():
    p = Page()
    p.header('[Backup] 필수 문장 선택과 사전 검사의 효과',
             '새 MACSum 영어 기사 발췌문 12개  |  같은 필수 문장·분량을 제공  |  독립 Codex 첫 응답 · 유료 모델 API 호출 0회',5)
    p.table(['관찰 항목','직접 쓴 수동 요청','도구가 만든 지침'],[
        ['수량이 충돌한 입력 4건','모델이 읽은 뒤 4/4건에서 조건 변경을 요청했다.','모델 호출 전에 4/4건 차단했다. 분량 변경을 선택한 뒤 4건 모두 지침이 열렸다.'],
        ['수량상 가능한 입력 8건','7건은 요약했고 1건은 맥락을 되물었다.','사전 검사에서 8/8건 모두 통과했다. 실행 결과는 요약 7건, 맥락 확인 1건이었다.'],
        ['실제 반환한 요약 7개','분량 준수 7/7, 필수 문장 의미 완전 보존 13/14.','분량 준수 7/7, 필수 문장 의미 완전 보존 14/14. 선박 종류 한 항목의 판정 차이다.'],
    ],[174,258,280],y=109,heights=[59,59,59],size=11.0)
    p.text('왜 맥락을 물었나',35,334,706,12.9,bold=True,maxh=23)
    p.text('필수 두 문장에 ‘그 남자’와 ‘그녀’가 등장했다. 분량에는 맞았지만 누구인지 밝히려면 앞 문장이 필요했다. '
           '두 방식 모두 이 기사에서는 요약을 보류했다. 위 14개는 실제 나온 요약의 필수 문장만 센 값이다.',35,359,705,11.0,maxh=37)
    p.text('별도 PersonalSum 실험',35,402,705,12.0,bold=True,maxh=22)
    p.text('노르웨이어 기사 16개에서 지정 문장 의미 보존은 공통 요청 2/16, 한 문장 지정 15/16이었다. '
           '다른 핵심 사실은 60/124에서 59/124로 바뀌었다. 사람이 표시한 구절을 썼으며 회의록·인수인계 효과는 별도 검증이 필요하다.',
           35,426,705,10.6,maxh=46)
    p.note('MACSum에서는 두 방식 모두 필수 문장을 받았다. PersonalSum에서는 지정 여부가 달라 두 실험의 효과 크기를 합칠 수 없다.',483)
    return p.finish()


def verification():
    p = Page()
    p.header('[Backup] 두 계정으로 확인한 동작', '임시 데이터베이스 · 브라우저 및 HTTP 검사 · 외부 모델 호출 0회', 6)
    p.table(['구분','화면에서 하는 일','확인할 점'], [
        ["팀 기준과 충돌","작성자는 합의된 값을 열고 이번 회의만 1~2문장·완전 발췌로 지정했다.","세 문장을 선택하면 복사를 보류하고, 분량을 늘린 뒤 실제 클립보드에 요청을 넣었다."],
        ["근거 세 종류","준비된 답을 붙여넣고 실제 번호, 없는 번호, 번호가 없는 답을 각각 확인했다.","실제 번호는 해당 원문으로 이동한다. 없는 번호는 표시하고 번호가 없으면 안내한다."],
        ["팀원과 비회원","둘째 계정이 모바일 화면에서 문단 링크를 열고 팀에 저장한 요약을 다시 확인했다.","로그아웃 상태와 팀 밖의 계정에는 원문을 공개하지 않는다. 다른 팀의 번호로도 열 수 없다."],
        ["검증 범위","로컬 예제 요약으로 저장·복사·반환·인용 위치를 검사했다.","실제 GPT의 인용 정확도, 팀원의 시간 절감, 사용자 만족도는 이번 기능 검사에서 측정하지 않았다."],
    ], [137, 295, 280], y=112, heights=[68]*4, size=11)
    p.note('출처 URL은 작성자가 등록한다. 외부 사이트를 읽거나 모델이 인용의 진위를 자동 판정하는 기능은 평가 대상에서 제외했다.', 473)
    return p.finish()


def next_steps():
    p = Page()
    p.header('[Backup] 차주 확인 항목과 완료 기준', '11/27 ~ 12/03  |  팀 발표 전 합의가 필요한 항목', 7)
    p.table(['구분','화면에서 하는 일','확인할 점'], [
        ["내용 대조","새 한국어 회의록에 결정·담당자·기한·미결 사항이 있는 위치를 미리 표시한다.","각 필수 항목의 누락과 원문 밖 주장을 사례별로 남긴다."],
        ["인용 대조","없는 번호 외에도 번호는 존재하지만 다른 문단인 사례를 포함한다.","문단 연결 성공과 의미가 맞는 인용을 별도로 기록한다."],
        ["기준 개정","이번 회의의 분량 변경과 팀 기본값 변경을 구분하는 시나리오를 팀원과 검토한다.","변경 사유·적용 시점·권한에 관해 합의한 내용과 미결 내용을 남긴다."],
        ["발표·제출","실제 팀원 PC에서 공유받은 문단을 다시 여는 시연을 진행한다.","참석 시연, 공식 제출 요건, 최종 팀 검토의 결과를 각각 기록한다."],
    ], [137, 295, 280], y=112, heights=[68]*4, size=11)
    p.note('코딩 답변 설정과 React 코드 스타일 비교는 보조 기능으로 운영한다.', 473)
    return p.finish()


def locations():
    p = Page()
    p.header('[Backup] GitHub 주소와 분석·설계서 위치','기존 게시 문서와 이번 주 로컬 실험 자료를 확인할 수 있는 위치',8)
    p.text('프로젝트 GitHub',35,114,708,14,bold=True,maxh=24)
    p.text(link(REPO,REPO),35,145,708,12,maxh=23)
    for i,(title,path,detail) in enumerate([
        ('전체 분석·설계서 v1.3','docs/system-design/README.md','분석과 요구사항, UC별 상세 흐름, 화면·데이터·API 설계 및 검증'),
        ('상세 WBS v3.4','docs/wbs/2026-11-18/README.md','15주 일정 · 16개 작업 · PDF 및 Excel 위치'),
        ('최종 발표 준비 자료','docs/final/2026-11-18/README.md','최종 보고서·발표·시연 영상·실행 안내'),
    ]):
        y=195+i*69
        p.text(link(title,REPO+'/blob/'+PUBLISHED+'/'+path),35,y,708,12,bold=True,maxh=24)
        p.text(path+'  |  '+detail,35,y+27,708,10.3,MUTED,maxh=21)
    p.text('11/26 회의록 설계 보완 및 검증 · 로컬 저장소 기준',35,413,708,12.2,bold=True,maxh=22)
    p.text('docs/system-design/team-minutes.md  ·  docs/verification/2026-11-26-minutes/README.md',
           35,441,708,10.6,maxh=23)
    p.note('위 분석·설계서와 WBS 링크는 이미 게시된 고정 버전(636a766)을 가리킨다. 이번 보고서와 새 실험의 위치는 로컬 기준이다.',484)
    return p.finish()


def main():
    writer = PdfWriter()
    for i,(title,fn) in enumerate([('표지',cover),('WBS',wbs),('금주 실적·차주 계획',weekly),
           ('팀 기준과 인수인계',scope),('필수 내용 보존 검증',experiment),('회의록 기능 검증',verification),
           ('차주 완료 기준',next_steps),('GitHub와 문서 위치',locations)]):
        writer.add_page(fn())
        writer.add_outline_item(title,i)
    writer.add_metadata({'/Title':'Revealed 주간보고서 v0.14 · 2026.11.27 보고',
                         '/Author':'윤정우 · 고차원','/Subject':'팀 회의록 보관, 필수 문장과 원문 근거 연결'})
    OUT.parent.mkdir(parents=True,exist_ok=True)
    with OUT.open('wb') as stream:
        writer.write(stream)
    for name in ['Revealed_최종제출_준비본_2026-11-18','Revealed_설계서_v1.2_WBS_v3.3']:
        folder=ROOT/'outputs'/name
        folder.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(OUT,folder/OUT.name)
    print(f'v0.14: {len(writer.pages)} pages')


if __name__ == '__main__':
    main()
