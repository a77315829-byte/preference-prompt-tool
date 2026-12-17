"""Build frontend first. Run with the project's Python and installed Chrome or Edge."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[3]
SOURCE = "팀은 금요일에 시연한다.\n민지가 자료를 준비한다.\n재검토는 목요일에 끝낸다."
RESULT = "민지가 자료를 준비한다. [근거 2] 시연은 금요일이다. [근거 1]"


def post(context, base, path, body):
    response = context.request.post(base + "/api" + path, data=body)
    assert response.ok, (path, response.status, response.text())
    return response.json()


def verify(browser, base):
    owner = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
    member = browser.new_context(viewport={"width": 390, "height": 844})
    guest = browser.new_context()
    for ctx in (owner, member, guest):
        ctx.route("**/*", lambda r: r.continue_() if urlsplit(r.request.url).hostname == "127.0.0.1" else r.abort())
    for ctx, name in [(owner, "minutesowner"), (member, "minutesmember")]:
        post(ctx, base, "/auth/signup", {"username": name, "password": "sample-offline-password14"})
    code = post(owner, base, "/teams", {"name": "학생팀 회의록", "domainKey": "summarization_ko"})["team"]["code"]
    session = post(member, base, "/sessions", {"domainKey": "summarization_ko", "sourceText": SOURCE, "demoMode": True})["session"]
    while not session["done"]:
        session = post(member, base, "/sessions/"+session["session_id"]+"/choices",
                       {"pairId": session["pair"]["pair_id"], "chosen": "a"})["session"]
    post(member, base, f"/teams/{code}/members", {"sessionId": session["session_id"]})
    p = owner.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(base)
    p.get_by_role("button", name="팀 기준 맞추기", exact=True).click()
    p.locator(".teams-group li").filter(has_text="학생팀 회의록").get_by_role("button", name="보기").click()
    p.get_by_role("button", name="팀 회의록 열기", exact=True).click()
    p.get_by_role("button", name="팀 기준으로 새 회의록").click()
    p.get_by_label("회의록 제목").fill("금요일 시연 준비")
    p.get_by_label("출처 웹 주소").fill("https://example.org/project/minutes")
    length, wording = p.locator(".minute-settings select").all()
    assert length.input_value() and wording.input_value()
    length.select_option("short")
    wording.select_option("fully")
    p.get_by_label("회의 원문").fill(SOURCE)
    p.get_by_role("button", name="팀 회의록에 저장").click()
    for text in SOURCE.splitlines():
        p.get_by_role("checkbox", name=text).check()
    p.get_by_role("button", name="조건 확인하고 프롬프트 만들기").click()
    expect(p.get_by_role("button", name="근거 번호와 함께 복사")).to_have_count(0)
    p.get_by_role("button", name="분량 늘리기").click()
    p.get_by_role("button", name="근거 번호와 함께 복사").click()
    prompt = p.evaluate("navigator.clipboard.readText()")
    assert all(s in prompt for s in SOURCE.splitlines()) and "[근거 1]" in prompt
    box = p.get_by_label("GPT 요약 붙여넣기")
    box.fill("번호 없는 주장입니다.")
    expect(p.get_by_text("연결할 [근거 번호]가 없습니다.")).to_be_visible()
    box.fill(RESULT + " [근거 99]")
    expect(p.get_by_text("[근거 99] (없는 문단)", exact=True)).to_be_visible()
    box.fill(RESULT)
    p.get_by_role("button", name="[근거 2]", exact=True).click()
    expect(p.locator(".minute-evidence blockquote")).to_have_text(SOURCE.splitlines()[1])
    expect(p.get_by_role("link", name="출처 사이트 열기")).to_have_attribute("href", "https://example.org/project/minutes")
    link = p.get_by_role("link", name="이 원문 문단 링크").get_attribute("href")
    p.get_by_role("button", name="이 요약을 팀에 저장").click()
    expect(p.get_by_text("팀 회의록에 요약을 저장했습니다.")).to_be_visible()
    p.get_by_role("checkbox", name=SOURCE.splitlines()[2]).uncheck()
    p.get_by_role("button", name="조건 확인하고 프롬프트 만들기").click()
    expect(p.get_by_label("GPT 요약 붙여넣기")).to_have_value(RESULT)
    expect(p.get_by_role("button", name="이 요약을 팀에 저장")).to_be_disabled()
    b = member.new_page()
    b.on("pageerror", lambda e: errors.append(str(e)))
    b.goto(link)
    expect(b.locator(".minute-evidence blockquote")).to_have_text(SOURCE.splitlines()[1])
    b.get_by_text("팀이 저장한 요약 (1)").click()
    b.get_by_role("button", name=RESULT, exact=False).click()
    b.get_by_role("button", name="[근거 1]", exact=True).click()
    expect(b.locator(".minute-evidence blockquote")).to_have_text(SOURCE.splitlines()[0])
    b.get_by_role("button", name="팀 기준으로 새 회의록").click()
    expect(b.get_by_label("회의 원문")).to_have_value("")
    expect(b.get_by_label("회의록 제목")).to_have_value("")
    g = guest.new_page()
    g.goto(link)
    expect(g.get_by_text("팀원 이름과 지침은 참여 후 공개됩니다.", exact=False)).to_be_visible()
    expect(g.locator(".team-minutes")).to_have_count(0)
    assert not errors, errors
    return {"passed": True, "desktop_owner": True, "mobile_member": True, "guest_denied": True,
            "clipboard": True, "known_missing_and_unknown_citations": True, "page_errors": errors,
            "summary_input": "fixed synthetic external response", "paid_api_calls": 0}


def main(check=verify):
    tmp = ROOT / "tmp"
    tmp.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="minutes-ui-", dir=tmp))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    guard = ROOT / "docs/verification/2026-11-17-readiness/offline.py"
    with (run / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, str(guard), "server"], cwd=ROOT, stdout=log, stderr=log,
                                  env={**os.environ, "VERIFY_RUN_DIR": str(run), "VERIFY_PORT": str(port)})
        try:
            with sync_playwright() as pw:
                for _ in range(100):
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.3):
                            break
                    except OSError:
                        if server.poll() is not None:
                            raise RuntimeError(f"Test server exited. See {run}")
                        time.sleep(.25)
                browser = pw.chromium.launch(channel=os.getenv("MINUTES_BROWSER", "chrome"), headless=True,
                                             args=["--disable-background-networking"])
                try:
                    result = check(browser, base)
                    print(json.dumps(result))
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
