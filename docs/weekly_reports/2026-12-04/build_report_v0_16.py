"""Week 13 course report and the December 4 test evidence."""
from datetime import date, timedelta
import json
from pathlib import Path
import sys

from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "2026-11-13"))
import build_report_v0_4 as layout

ROOT = layout.ROOT
OUT = ROOT / "output/pdf/Revealed_진행현황_주간보고서_v0.16.pdf"
REPO = "https://github.com/a77315829-byte/preference-prompt-tool"
REF = "636a766f717f398951fb5e693d0e29b97ea95585"
ACTUAL, PLAN = "11/27 ~ 12/03", "12/04 ~ 12/10"
GRAY, TEAL, MUTED = layout.GRAY, layout.TEAL, layout.MUTED


class Page(layout.ReportPage):
    def footer(self, number, backup=False, old_number=None):
        self.text(f"Revealed  |  2026.12.04(금) 보고  |  실적 {ACTUAL}  |  차주 계획 {PLAN}",
                  34, 520, 620, 8, MUTED, maxh=13)
        self.text(f"v0.16    {number}", 650, 518, 96, 9, MUTED, align=2, maxh=15)


def cover():
    original = PdfReader(layout.TEMPLATE).pages[0]
    p = Page()
    p.text("선호 기반 프롬프트 자동 생성 도구",35,192,463,20,"#FFFFFF",True,maxh=32)
    p.text("팀 Revealed  ·  윤정우 · 고차원",35,228,465,14,"#FFFFFF",maxh=24)
    p.text("2026.12.04(금) 보고  |  13주차  |  v0.16",35,379,710,15,bold=True,maxh=25)
    p.text(f"금주 실적 {ACTUAL}   |   차주 계획 {PLAN}",35,412,710,13,MUTED,maxh=22)
    p.text("본 보고 1~3쪽  ·  12/04 통합·단위테스트 실행 결과 4~5쪽",35,443,710,10.5,MUTED,maxh=18)
    original.merge_page(p.finish())
    return original


def wbs():
    p = Page()
    p.header("1. 프로젝트 일정 - WBS","15주 학기 계획  |  금주 실적 12주차 · 보고 13주차  |  WBS v3.4 기준",2)
    tasks=json.loads((ROOT/"docs/wbs/2026-11-18/wbs-v3.4.json").read_text(encoding="utf-8"))["tasks"]
    phases={"1":"분석","2":"설계","3":"구현","4":"검증","5":"정리"}
    gx,cw,top,rh=345,401/15,151,19
    p.rect(34,111,712,40,GRAY)
    p.rect(gx+12*cw,111,cw,40,"#B54A2F")
    for x,w,label in [(34,35,"단계"),(69,31,"ID"),(100,202,"작업·산출물"),(302,43,"담당*")]:
        p.text(label,x,122,w,9.2,"#FFFFFF",True,maxh=17,align=1)
    for i,day in enumerate(layout.WEEKS):
        p.text(f"{i+1}주",gx+i*cw,116,cw,8.9,"#FFFFFF",True,maxh=15,align=1)
        p.text(day.strftime("%m/%d"),gx+i*cw,135,cw,7.5,"#FFFFFF",maxh=12,align=1)
    for i,t in enumerate(tasks):
        y=top+i*rh
        p.rect(34,y,712,rh,"#F1F4F5" if i%2 else "#FFFFFF")
        p.rect(gx+12*cw,y,cw,rh,"#FFF0D9")
        for value,x,w in [(phases[t["group"]],36,31),(t["id"],71,27),
                          (t["name"],104,194),("윤정우" if t["group"] in ("2","3") else "공동",304,39)]:
            p.text(value,x,y+4,w,8.5,maxh=13,align=0 if x==104 else 1)
        first,last=date.fromisoformat(t["start"]),date.fromisoformat(t["end"])
        for j,day in enumerate(layout.WEEKS):
            if first <= day+timedelta(days=6) and last >= day:
                p.rect(gx+j*cw+3,y+5,cw-6,9,"#E5EAEE","#8A9EAD")
        if t["id"]=="4.2":
            p.rect(gx+12*cw+5,y+6,cw-10,7,TEAL)
        p.line(34,y+rh,746,y+rh,"#DCE1E3",.5)
    for x in [34,69,100,302]+[gx+i*cw for i in range(16)]:
        p.line(x,top,x,top+len(tasks)*rh,"#DAE1E4",.5)
    p.note("*담당과 회색 칸은 기존 계획 기준. 붉은 머리글은 보고 주차, 초록 칸은 12/04 기록이 있는 4.2 검증 활동.",481)
    return p.finish()


def weekly():
    p=Page()
    p.header("2. 프로젝트 진행현황","",3)
    for x,label,color in [(34,f"금주 실적 ({ACTUAL})","#808080"),(390,f"차주 계획 ({PLAN})",GRAY)]:
        p.rect(x,84,356,32,color)
        p.text(label,x+9,89,338,13,"#FFFFFF",True,maxh=21,align=1)
    for x in (34,335,390,691,746):
        p.line(x,116,x,400,"#C7CDD0",.7)
    achieved=[
        ("통합테스트 실행 및 재검증","회의록·지침·인수인계 등 5개 시나리오 통과.<br/>로그아웃 초안 수정 후 전체 시나리오 재실행 완료.","~12/03"),
        ("단위·회귀 및 서버 검사","프런트 138개, 서버·데이터 175개 통과.<br/>Windows 권한 제한으로 1개 건너뜀.","~12/03"),
    ]
    planned=[
        ("검증 자료 확인","결과표, 이슈 재검증, 화면 근거를 팀과 대조.<br/>공유 자료에 검증 범위와 실행일을 명시.","~12/10"),
    ]
    for x,items in [(34,achieved),(390,planned)]:
        for i,(title,body,day) in enumerate(items):
            y=124+i*68
            p.rect(x+9,y+6,3.5,3.5,"#111111")
            p.text(title,x+19,y,277,11.5,bold=True,maxh=19)
            p.text(body,x+19,y+22,277,10,maxh=34)
            p.text(day,x+304,y+13,48,8.8,maxh=27,align=1)
    p.text("12/03 마감 실적에 반영 · 실제 시험 및 재검증 12/04",
           53,281,276,9,MUTED,maxh=28)
    for x,title in [(34,"주요 이슈 및 의사결정 사항"),(390,"프로젝트 요청 사항")]:
        p.rect(x,400,356,30,"#EEEEEE")
        p.text(title,x+8,406,340,11.7,bold=True,maxh=20,align=1)
        p.line(x,430,x,494,"#C7CDD0",.7)
    p.line(746,430,746,494,"#C7CDD0",.7)
    for y in (400,430,494):
        p.line(34,y,746,y,"#C7CDD0",.7)
    return p.finish()


def scenarios():
    p=Page()
    p.header("[Backup] 통합테스트 시나리오와 결과","12/04 로컬 재실행  |  브라우저 5개 시나리오 통과  |  유료 모델 API 호출 0회",4)
    data=[
        ("IT-01 팀 회의록","팀 기준 저장, 요약 충돌 조정, 근거 문단 열기 및 비회원 접근 차단","통과"),
        ("IT-02 내 공간","개인 페이지 재열기, 팀 TXT 회의록 가져오기, 다른 계정의 개인 기록 차단","통과"),
        ("IT-03 요약 조건","원문·선택 상한, 필수 문장과 분량 충돌, 적용 가능한 해결 방법","8단계 통과"),
        ("IT-04 지침·코딩","저장한 지침을 새 원문에 적용, 코딩 답변 방식 설정 및 React 스타일 비교","6단계 통과"),
        ("IT-05 인수인계","첨부·공유·이어받기, 권한 변경, 로그아웃·재로그인","18단계 통과"),
    ]
    p.table(["시나리오","확인한 업무 흐름","결과"],data,[146,429,137],y=110,heights=[59]*5,size=11)
    p.note("실제 운영용 화면 빌드와 로컬 HTTP 서버를 연결했다. 서로 다른 쿠키를 가진 합성 계정과 임시 SQLite를 사용했다.",476)
    return p.finish()


def verification():
    p=Page()
    p.header("[Backup] 단위·회귀 검사와 결함 재검증","12/04 최신 빌드 기준",5)
    p.table(["검사","확인 범위","결과"],[
        ("프런트엔드","화면 상태, 입력 처리, 지침 및 팀 작업 흐름","138개 통과"),
        ("IT-06 서버·데이터","요약 조건, API 권한·저장, 인수인계·첨부, SQLite 백업·복원","175개 통과 · 1개 건너뜀"),
        ("운영용 화면 빌드","현재 작업 트리의 프런트엔드 운영 빌드","성공"),
    ],[154,356,202],y=109,heights=[47]*3,size=11)
    for i,(tag,t) in enumerate([
        ("발견","서버 로그아웃 직후 다른 주소로 이동하면 탭에 임시 초안이 남는 경우가 있었다."),
        ("수정","로그아웃 확인 즉시 탭 초안을 삭제하도록 수정했다."),
        ("재검증","로그아웃 후 기존 작업 접근이 거절되고 초안은 삭제됐다. 재로그인하자 서버 저장본이 열렸다."),
    ]):
        y=325+i*43
        p.text(tag,35,y,63,11,bold=True,maxh=18)
        p.text(t,103,y,637,11,maxh=31)
    p.note("Windows 심볼릭 링크 생성 권한이 필요한 서버 검사 1개를 건너뛰었다. 공개 배포 환경과 실제 모델 응답 품질은 별도다.",475)
    return p.finish()


def locations():
    p=Page()
    p.header("[Backup] GitHub와 검증 근거","게시 문서와 12/04 로컬 실행 기록 위치",6)
    p.text(f'<link href="{REPO}"><u>{REPO}</u></link>',35,118,710,13,bold=True,maxh=25)
    for i,(title,path) in enumerate([
        ("전체 분석·설계서","docs/system-design/README.md"),
        ("상세 WBS","docs/wbs/2026-11-18/README.md"),
    ]):
        y=185+i*68
        p.text(f'<link href="{REPO}/blob/{REF}/{path}"><u>{title}</u></link>',35,y,710,12,bold=True,maxh=24)
        p.text(path,35,y+25,710,10.5,MUTED,maxh=20)
    p.text("12/04 통합테스트 시나리오·결과와 실행 방법",35,333,710,12,bold=True,maxh=24)
    p.text("docs/verification/2026-12-04-integration/README.md",35,360,710,10.5,MUTED,maxh=20)
    p.text("브라우저 로그  tmp/integration-20261204-verified/<br/>서버 JUnit  tmp/integration-20261204-api/junit.xml",
           35,397,710,10.5,maxh=38)
    p.note("GitHub 링크는 기존에 게시한 고정 버전이다. 12/04 검증 기록과 결과 파일은 로컬 저장소 기준이다.",475)
    return p.finish()


if __name__ == "__main__":
    writer=PdfWriter()
    for i,(title,fn) in enumerate([("표지",cover),("WBS",wbs),("진행현황",weekly),
                                   ("통합테스트",scenarios),("단위·회귀와 재검증",verification),("자료 위치",locations)]):
        writer.add_page(fn())
        writer.add_outline_item(title,i)
    writer.add_metadata({"/Title":"Revealed 13주차 주간보고서 v0.16","/Author":"Revealed"})
    OUT.parent.mkdir(parents=True,exist_ok=True)
    with OUT.open("wb") as f:
        writer.write(f)
