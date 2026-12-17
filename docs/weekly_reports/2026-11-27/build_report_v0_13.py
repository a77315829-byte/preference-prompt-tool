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

OUT = ROOT / 'output/pdf/Revealed_진행현황_주간보고서_v0.13.pdf'
REPO = 'https://github.com/a77315829-byte/preference-prompt-tool'
PUBLISHED = '636a766f717f398951fb5e693d0e29b97ea95585'
GRAY, MUTED, TEAL = layout.GRAY, layout.MUTED, layout.TEAL
SOURCES = {
    'Granola 템플릿': 'https://docs.granola.ai/help-center/taking-notes/customise-notes-with-templates',
    'Granola 요약': 'https://docs.granola.ai/help-center/taking-notes/ai-enhanced-notes',
    'Fellow 회의록': 'https://help.fellow.ai/en/articles/9844905-customize-your-ai-meeting-notes-with-templates',
    'Fathom 표시': 'https://www.fathom.ai/features/highlights',
    'Fathom 지침': 'https://help.fathom.video/en/articles/3239809',
    'Langfuse 버전': 'https://langfuse.com/docs/prompt-management/features/prompt-version-control',
}


def link(label, url):
    return f'<link href="{url}" color="#164E8A"><u>{label}</u></link>'


class Page(layout.ReportPage):
    def footer(self, number, backup=False, old_number=None):
        self.text(f'Revealed  |  {REPORT_DAY:%Y.%m.%d}(금) 보고  |  실적 {ACTUAL}  |  차주 계획 {PLAN}',
                  34, 520, 620, 8, MUTED, maxh=13)
        self.text(f'v0.13    {number}', 650, 518, 96, 9, MUTED, align=2, maxh=15)


def cover():
    page = PdfReader(layout.TEMPLATE).pages[0]
    p = Page()
    p.text('선호 기반 프롬프트 자동 생성 도구', 35, 192, 463, 20, '#FFFFFF', True, maxh=32)
    p.text('팀 Revealed  ·  윤정우 · 고차원', 35, 228, 465, 14, '#FFFFFF', maxh=24)
    p.text(f'{REPORT_DAY:%Y.%m.%d}(금) 보고  |  12주차  |  v0.13', 35, 379, 710, 15, bold=True, maxh=25)
    p.text(f'금주 실적 {ACTUAL}   |   차주 계획 {PLAN}', 35, 412, 710, 13, MUTED, maxh=22)
    p.text('본 보고 1~3쪽  ·  기능 범위와 검증 근거 4~8쪽',
           35, 443, 710, 10.5, MUTED, maxh=18)
    page.merge_page(p.finish())
    return page


def wbs():
    p = Page()
    p.header('1. 프로젝트 일정 - WBS', '15주 학기 계획  |  실적 11주차 · 보고 12주차  |  상세 WBS v3.4', 2)
    tasks = json.loads((ROOT / 'docs/wbs/2026-11-18/wbs-v3.4.json').read_text(encoding='utf-8'))['tasks']
    active = {'1.1', '1.2', '1.3', '3.3', '4.1'}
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
    p.note('*담당은 기존 팀 계획 기준. 이번 주에는 범위·요구사항 정리, 진행 관리, 저장 기준 재사용 보완, 요약 비교 검증을 수행했다.',485)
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
        ('기능 개선','보관한 요약 지침의 분량·표현·초점을 복원하고<br/>새 원문과 필수 문장을 다시 확인하도록 보완했다.'),
        ('프롬프트 검증','새 뉴스 발췌문 12개로 수동 요청과 비교했다.<br/>수량 충돌 4건을 생성 전에 모두 차단했다.'),
        ('팀 공유·권한 점검','개인용·팀용 지침의 재사용 경로를 대조했다.<br/>팀용에서 필수 문장 검사로 이어질 지점을 찾았다.'),
        ('분석·설계 범위 정리','공식 문서로 유사 도구 4개를 비교했다.<br/>회의록 적용을 주력, 코딩을 보조 기능으로 제안했다.'),
    ]
    planned = [
        ('팀 지침으로 새 회의록 열기','팀 기준의 분량·표현·초점을 불러오고<br/>지난 회의 원문과 필수 문장은 비운다.','~11/30'),
        ('앞 문맥 확인 화면 만들기','필수 문장에 인물이나 결정 대상이 생략된 경우<br/>앞 문장을 보고 분량·재서술 여부를 고르게 한다.','~12/01'),
        ('새 회의록으로 검증하기','수량 충돌·맥락 부족·정상 입력에서 수동·현재·<br/>개선본의 사전 안내와 결정·담당자 보존을 비교한다.','~12/02'),
        ('두 계정으로 인수인계 시연','새 팀원이 최신 기준으로 다음 회의록을 여는지,<br/>한 번의 예외가 기본값을 바꾸지 않는지 확인한다.','~12/03'),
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
    p.header('[Backup] 팀원이 바뀌어도 같은 방식으로 기록하기',
             '사용 장면  |  팀의 반복 기준, 개별 회의의 원문 근거, 지속적인 기준 변경을 구분한다.',4)
    p.table(['구분','학생 팀 회의 예시','이번 주 확인 사항과 다음 작업'],[
        ['팀의 반복 기준','매주 결정 사항·담당자 위주로<br/>1~2문장만 남긴다.','예시 비교로 팀원 선호를 모아 팀 지침을 볼 수 있다. 개인 보관함의 확정 요약 지침은 다음 원문에서 조건을 복원한다.'],
        ['이번 회의의 예외','“민지가 금요일에 시연한다”를<br/>이번 요약에 꼭 남기고 싶다.','조건 확인 화면에서 원문 문장을 고른다. 필수 세 문장을 그대로 두 문장 안에 넣으려 하면 복사 전에 분량·표현 변경 등을 요청한다.'],
        ['팀 기준 개정','다음 회의부터 모든 요약에<br/>결정 사유도 남기기로 합의한다.','개인 지침 수정과 팀 선호 갱신은 가능하다. 합의한 요약 기준에 버전·변경 이유를 붙여 새 팀원이 쓰는 경로는 다음 작업이다.'],
        ['신규 팀원 인계','현 담당자가 남은 일과 근거를<br/>기록하고 다음 담당자를 지정한다.','지정 팀원에게 작업·프롬프트를 공유하고 이어받는 기능이 있다. 팀 기준으로 새 문서를 열어 필수 문장까지 재검사하는 연속 시연은 남았다.'],
    ],[122,215,375],y=112,heights=[68,68,68,68],size=11.0)
    p.text('이번 기준으로 만든 요청문에는 새 원문과 필수 문장을 함께 넣는다. 내보내기 흐름에서는 사용자가 선택한 AI가 요약한다.',
           35,432,706,11.1,bold=True,maxh=36)
    p.note('급하게 분량을 늘린 한 번의 요청과, 이후 회의에도 적용할 팀 기준 개정을 따로 기록하는 방향을 제안한다.',481)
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


def market():
    p = Page()
    p.header('[Backup] 유사 서비스와 구현 범위 비교','공식 문서 비교  |  제품명 옆의 링크에서 기능 설명을 열 수 있다.',6)
    labels = {name:link(name,href) for name,href in SOURCES.items()}
    p.table(['제품·출처','이미 제공하는 기능','우리 프로젝트에서의 의미'],[
        [labels['Granola 템플릿']+'<br/>'+labels['Granola 요약'],'맞춤 템플릿 편집·같은 회사 도메인 공유. 회의 전사와 개인 메모를 합쳐 요약하고 원문 위치를 보여준다.','팀 양식과 회의별 강조점을 함께 쓰는 가장 가까운 사례다. 학생 팀이 쓰는 계정과 선택 절차를 명확히 할 필요가 있다.'],
        [labels['Fellow 회의록'],'결정·할 일 등 섹션과 자연어 지시를 정한 템플릿을 반복 회의에 적용하고 녹취 시점에 연결한다.','회의 기록의 자동화와 출처 확인이 강점이다. 팀 공통 양식만으로는 차이를 설명하기 어렵다.'],
        [labels['Fathom 표시']+'<br/>'+labels['Fathom 지침'],'전사에서 중요한 구간을 표시해 공유하고, 요약 템플릿에 무엇을 담을지 지시할 수 있다.','중요 부분 선택도 이미 가능하다. 표시한 문장을 필수 조건으로 넣고 길이 충돌을 미리 푸는 과정을 보여줘야 한다.'],
        [labels['Langfuse 버전'],'프롬프트의 버전·변경 차이를 확인하고, 운영 레이블을 이전 버전으로 돌릴 수 있다.','버전 관리도 기존 기능이다. 팀이 합의한 기준과 이번 회의만의 예외를 구분할 때 참고할 사례다.'],
    ],[117,287,308],y=109,heights=[65,65,65,65],size=10.7)
    p.text('비교한 공식 문서에서는 필수 발췌 문장 수와 분량의 모순을 모델 호출 전에 차단하는 동일 절차를 확인하지 못했다.',
           35,422,706,11.3,bold=True,maxh=36)
    p.note('공식 문서에 나온 기능 범위를 대조했다. 경쟁 제품의 전체 기능 실측이나 요약 품질 비교를 수행한 결과는 아니다.',484)
    return p.finish()


def next_steps():
    p = Page()
    p.header('[Backup] 다음 주에 무엇을 확인할 것인가','11/27 ~ 12/03  |  코딩 두 기능은 유지하고 개발·평가의 중심을 회의록 요약에 둔다.',7)
    p.table(['다음 작업','완료를 확인하는 방법'],[
        ['팀 기준을 새 문서에 적용','A 계정에서 요약 기준을 정하고 B 계정에서 최신 기준을 연다. 분량·표현·초점은 이어지고 이전 원문·필수 문장은 비었는지 확인한다.'],
        ['이번 예외와 기준 개정 분리','한 번의 요약에만 분량을 늘려도 팀 기본값이 같은지 확인한다. 이후 팀 기준을 명시적으로 개정하면 다음 작업에서 변경 버전과 이유를 확인한다.'],
        ['수량과 맥락을 따로 평가','새 회의록에 수량 충돌·대명사 맥락 부족·정상 사례를 섞는다. 모델 실행 전 차단·맥락 안내·정상 입력 오차단을 따로 센다.'],
        ['인수인계 결과 확인','처음 만든 요약에서 결정·담당자·기한·미결 안건을 원문과 대조한다. 기술적 두 계정 시연과 신규 사용자의 시간 절감·만족도는 각각 따로 평가한다.'],
    ],[201,511],y=110,heights=[58]*4,size=11.0)
    p.text('코딩의 역할',35,394,705,12.4,bold=True,maxh=23)
    p.text('AI 답변 방식 설정과 React 코드 스타일 비교를 같은 지침 작성 방식을 적용한 보조 기능으로 유지한다. '
           '이번 주 실적과 다음 회의록 검증에 코딩 성과를 합산하지 않는다.',35,421,705,11.1,maxh=39)
    p.note('지난 보고의 팀원 PC 실행·참석 리허설·공식 제출 요건·최종 팀 검토는 이번 주 확보한 자료에서 완료 증빙을 확인하지 못했다.',484)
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
    p.text('이번 주 검증 기록 · 로컬 저장소 기준',35,413,708,12.2,bold=True,maxh=22)
    p.text('benchmarks/summary_matched_preflight/README.md  ·  benchmarks/personalsum_one_sentence/README.md',
           35,441,708,10.6,maxh=23)
    p.note('위 분석·설계서와 WBS 링크는 이미 게시된 고정 버전(636a766)을 가리킨다. 이번 보고서와 새 실험의 위치는 로컬 기준이다.',484)
    return p.finish()


def main():
    writer = PdfWriter()
    for i,(title,fn) in enumerate([('표지',cover),('WBS',wbs),('금주 실적·차주 계획',weekly),
           ('팀 기준과 인수인계',scope),('필수 내용 보존 검증',experiment),('유사 제품 비교',market),
           ('차주 완료 기준',next_steps),('GitHub와 문서 위치',locations)]):
        writer.add_page(fn())
        writer.add_outline_item(title,i)
    writer.add_metadata({'/Title':'Revealed 주간보고서 v0.13 · 2026.11.27 보고',
                         '/Author':'윤정우 · 고차원','/Subject':'팀 요약 기준 재사용과 필수 문장 검증'})
    OUT.parent.mkdir(parents=True,exist_ok=True)
    with OUT.open('wb') as stream:
        writer.write(stream)
    for name in ['Revealed_최종제출_준비본_2026-11-18','Revealed_설계서_v1.2_WBS_v3.3']:
        folder=ROOT/'outputs'/name
        folder.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(OUT,folder/OUT.name)
    print(f'v0.13: {len(writer.pages)} pages')


if __name__ == '__main__':
    main()
