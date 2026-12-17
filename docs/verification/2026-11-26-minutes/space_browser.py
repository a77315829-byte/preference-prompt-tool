"""Exercise personal writing, transcript import and citation deep links in the offline server."""
from urllib.parse import urlsplit

from playwright.sync_api import expect
from browser import main, post


def verify(browser, base):
    owner = browser.new_context(viewport={"width": 1100, "height": 850})
    guest = browser.new_context(viewport={"width": 390, "height": 844})
    for context in (owner, guest):
        context.route("**/*", lambda route: route.continue_() if urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
    credentials = {"username": "workspaceowner", "password": "space-test-password"}
    post(owner, base, "/auth/signup", credentials)
    team = post(owner, base, "/teams", {"name": "프로젝트 회의", "domainKey": "summarization_ko"})["team"]
    owner.clear_cookies()
    p = owner.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(base)
    p.get_by_role("button", name="로그인", exact=True).click()
    p.get_by_label("아이디", exact=True).fill(credentials["username"])
    p.get_by_label("비밀번호", exact=True).fill(credentials["password"])
    p.locator(".auth-form").get_by_role("button", name="로그인").click()
    expect(p.get_by_role("heading", name="내 회의록", exact=True)).to_be_visible()
    p.get_by_role("link", name="새 페이지").click()
    p.get_by_label("페이지 제목").fill("개인 회의 준비")
    p.get_by_role("textbox", name="본문", exact=True).fill("검토할 안건")
    p.get_by_role("button", name="페이지 저장").click()
    expect(p.get_by_text("내 페이지에 저장했습니다.")).to_be_visible()
    p.reload()
    expect(p.get_by_role("textbox", name="본문", exact=True)).to_have_value("검토할 안건")
    p.get_by_role("link", name="내 회의록").click()
    p.get_by_text("가져오기 설정 · 제목과 요약 기준").click()
    p.get_by_label("우선 주제").fill("기한")
    p.get_by_label("GPT에 전달할 추가 지침").fill("기한을 원문 표기로 적으세요.")
    p.get_by_role("button", name="내 기본 요약 기준으로 저장").click()
    expect(p.get_by_text("다음 가져오기에도 이 기준을 사용합니다.")).to_be_visible()
    transcript = "첫 회의입니다.\n시안을 공유했습니다.\n지민이 목요일까지 배포하기로 했습니다."
    p.get_by_label("회의 기록 붙여넣기").evaluate("""(el, text) => {
        const data = new DataTransfer(); data.setData('text/plain', text);
        el.dispatchEvent(new ClipboardEvent('paste', {clipboardData:data,bubbles:true,cancelable:true}));
    }""", transcript)
    expect(p.get_by_role("heading", name="원문 발췌 요약")).to_be_visible()
    citation = p.get_by_role("link", name="[근거 3]", exact=True)
    source_link = citation.get_attribute("href")
    citation.click()
    expect(p.locator("#meeting-evidence blockquote")).to_have_text(transcript.splitlines()[2])
    p.get_by_role("button", name="조건 확인하고 프롬프트 만들기").click()
    p.get_by_text("GPT에 전달할 프롬프트 보기").click()
    expect(p.locator("pre.minute-text")).to_contain_text("기한을 원문 표기로 적으세요.")
    p.get_by_label("GPT 요약 붙여넣기").fill("배포 기한은 목요일입니다. [근거 3]")
    p.get_by_role("button", name="이 요약을 내 회의록에 저장").click()
    expect(p.get_by_text("내 회의록에 요약을 저장했습니다.")).to_be_visible()
    p.reload()
    saved = p.locator("section.minute-auto").filter(has_text="최근 저장한 요약")
    expect(saved.get_by_role("link", name="[근거 3]")).to_have_attribute("href", source_link)
    p.get_by_role("link", name=team["name"]).click()
    p.get_by_label("텍스트 파일 가져오기").set_input_files({"name": "팀 싱크.txt", "mimeType": "text/plain", "buffer": transcript.encode()})
    expect(p.get_by_role("heading", name="팀 싱크", exact=True)).to_be_visible()
    assert "room=" in p.url
    p.get_by_role("link", name="← 회의록 목록").click()
    expect(p.locator(".space-list").get_by_role("link", name="팀 싱크")).to_be_visible()
    m = guest.new_page()
    m.goto(base + "/" + source_link)
    expect(m.locator(".auth-form")).to_be_visible()
    post(guest, base, "/auth/signup", {"username":"workspacereader", "password":"space-reader-password"})
    m.reload()
    expect(m.get_by_role("alert")).to_contain_text("찾을 수 없습니다")
    m.goto(base + "/?view=space")
    expect(m.get_by_role("heading", name="내 회의록", exact=True)).to_be_visible()
    assert m.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    return {"personal_page": True, "paste": True, "team_file": True, "linked_summaries": True, "permissions": True, "mobile": True}


if __name__ == "__main__":
    main(verify)
