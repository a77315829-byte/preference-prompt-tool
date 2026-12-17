import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

import meeting_ai
from meeting_import import DEFAULT
from tests.test_personal_prompts import request, signup
from tests.test_team import server
from tests.test_team_minutes import create_team

QUOTE, RUN = "/my-space/ai-quote", "/my-space/ai-summary"


def test_default_personal_summary_ignores_presets_and_keeps_cost_confirmation(server, monkeypatch):
    owner = signup(server, "alice")
    custom = {**DEFAULT, "length": "short", "instructions": "인사만 정리"}
    assert not request(server, "/my-space", cookie=owner)[1]["hasPreset"]
    assert request(server, "/my-space/settings", custom, owner)[0] == 200
    assert request(server, "/my-space", cookie=owner)[1]["hasPreset"]
    doc = {"id": str(uuid4()), "title": "회의", "source": "일정을 확정했다.",
           "summaryMode": "default", "settings": custom}
    seen = []
    monkeypatch.setenv("PPT_MINUTES_AI_LIVE", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")

    def stub(payload):
        seen.append(json.loads(payload)["기준"])
        return {"items": [{"group": "결정 사항", "text": "일정을 확정했다.", "refs": [1]}]}

    monkeypatch.setattr(meeting_ai, "generate", stub)
    assert request(server, "/my-space/import", doc, owner)[0] == 200
    body = {"id": doc["id"]}
    token = request(server, QUOTE, body, owner)[1]["token"]
    assert request(server, RUN, body, owner)[0] == 409
    assert not seen
    assert request(server, RUN, {**body, "confirm": token}, owner)[0] == 200
    assert list(seen[0]) == ["주요 논의 분량"] and "제한하지" in seen[0]["주요 논의 분량"]
    assert request(server, "/my-space", cookie=owner)[1]["settings"] == custom
    doc.pop("summaryMode")
    assert request(server, "/my-space/import", doc, owner)[0] == 409
    doc["id"] = str(uuid4())
    assert request(server, "/my-space/import", doc, owner)[0] == 200
    body = {"id": doc["id"]}
    assert request(server, RUN, {**body, "confirm": token}, owner)[0] == 409
    body["confirm"] = request(server, QUOTE, body, owner)[1]["token"]
    assert request(server, RUN, body, owner)[0] == 200
    assert seen[1]["추가 지침"] == custom["instructions"]


def test_sentence_addresses_preserve_whitespace_and_repetitions():
    text = '\n  오늘은 3.5 버전입니다. “네.”\r\n\r\n같은 말. 같은 말.\n끝'
    pieces = meeting_ai.lines(text)
    assert "".join(pieces) == text
    assert [part.strip() for part in pieces] == ["오늘은 3.5 버전입니다.", "“네.”", "같은 말.", "같은 말.", "끝"]


def test_summary_team_policy_is_reused_without_comparison(server):
    owner = signup(server, "owner")
    team = create_team(server, owner)
    path = f"/teams/{team}/minutes"
    basis = request(server, path, cookie=owner)[1]["basis"]
    policy = {"length": "long", "extractiveness": "normal", "topic": "담당자"}
    draft = {"basis": basis["token"], "profile": policy, "instructions": "후속 조치 우선"}
    token = request(server, path + "/basis", draft, owner)[1]["basis"]["token"]
    body = {"team": team, "basis": token, "title": "공유", "id": str(uuid4()),
            "source": "팀장이 검토한다.", "settings": DEFAULT}
    assert request(server, "/my-space/import", body, owner)[0] == 200
    doc = request(server, path + "/" + body["id"], cookie=owner)[1]["minute"]
    assert doc["profile"] == policy and doc["instructions"] == draft["instructions"]


def test_private_quote_confirm_cache_and_guard(server, monkeypatch):
    owner, other = [signup(server, name) for name in ("owner", "other")]
    doc = {"id": str(uuid4()), "title": "주간회의", "source": "시연한다. 민지가 맡는다.\n" + "중간 발언 " * 2310 + "\n기한은 금요일.",
           "settings": {**DEFAULT, "instructions": "담당자 중심"}}
    ids = request(server, "/my-space/import", doc, owner)[1]["ids"]
    assert len(ids) > 1
    body = {"id": ids[0]}
    assert request(server, QUOTE, body, other)[0] == 404
    assert request(server, QUOTE, body)[0] == 401
    quote = request(server, QUOTE, body, owner)[1]
    assert not quote["available"] and quote["usd"] > 0
    assert request(server, RUN, body, owner)[0] == 409
    body["confirm"] = quote["token"]
    assert request(server, RUN, body, owner)[0] == 400
    monkeypatch.setenv("PPT_MINUTES_AI_LIVE", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    seen = []

    def create(**kwargs):
        seen.append(kwargs)
        payload = json.loads(kwargs["input"])
        assert payload["기준"]["추가 지침"] == "담당자 중심"
        last = max(map(int, payload["원문"]))
        assert payload["원문"][str(last)] == "기한은 금요일."
        item = {"group": "할 일", "text": "민지가 금요일까지 맡는다.", "refs": [2, last]}
        return SimpleNamespace(status="completed", output_text=json.dumps({"items": [item]}))

    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create)))
    assert request(server, RUN, body, other)[0] == 404
    assert request(server, RUN, body, owner)[0] == 200
    assert request(server, RUN, {**body, "id": ids[-1]}, owner)[1]["cached"]
    assert len(seen) == 1 and seen[0]["store"] is False
    assert request(server, QUOTE, body, owner)[1]["usd"] == 0
    for key in ids:
        result = request(server, "/my-space/minutes/" + key, cookie=owner)[1]["minute"]["ai_summary"]
        assert "".join(result["pieces"]) == doc["source"]
        assert result["pieces"][1].strip() == "민지가 맡는다."


def test_team_instructions_and_invalid_results(server, monkeypatch):
    a, b, c = [signup(server, name) for name in ("alice", "bobby", "other")]
    profile = {"language": "TypeScript", "framework": "React", "preferences": {
        "explanation": "brief", "comments": "essential", "structure": "compact", "output": "complete"}}
    code = request(server, "/coding-work/teams", {"name": "개발팀", "profile": profile}, a)[1]["team"]["code"]
    assert request(server, f"/coding-work/teams/{code}/join", {}, b)[0] == 200
    path = f"/teams/{code}/minutes"
    old = request(server, path, cookie=a)[1]["basis"]["token"]
    basis = {"profile": {"length": "short", "extractiveness": "high", "topic": "위험"},
             "instructions": "이슈별로 구분", "basis": old}
    assert request(server, path + "/basis", basis, b)[0] == 403
    current = request(server, path + "/basis", basis, a)[1]["basis"]["token"]
    note = {"team": code, "title": "시연", "id": str(uuid4()), "basis": old, "settings": DEFAULT, "summaryMode": "default",
            "source": "논의를 시작합니다. 금요일 시연입니다."}
    assert request(server, "/my-space/import", note, b)[0] == 409
    assert request(server, "/my-space/import", {**note, "basis": current}, b)[0] == 200
    body = {"team": code, "id": note["id"]}
    assert request(server, QUOTE, body, c)[0] == 403
    body["confirm"] = request(server, QUOTE, body, b)[1]["token"]
    monkeypatch.setenv("PPT_MINUTES_AI_LIVE", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    refs = [99]

    def stub(payload):
        policy = json.loads(payload)["기준"]
        assert policy["추가 지침"] == "이슈별로 구분" and policy["우선 주제"] == "위험"
        return {"items": [{"group": "결정 사항", "text": "금요일 시연", "refs": refs}]}

    monkeypatch.setattr(meeting_ai, "generate", stub)
    assert request(server, RUN, body, b)[0] == 400
    url = path + "/" + note["id"]
    assert "ai_summary" not in request(server, url, cookie=a)[1]["minute"]
    refs[:] = [2]
    assert request(server, RUN, body, b)[0] == 200
    assert request(server, RUN, body, c)[0] == 403
    assert request(server, url, cookie=c)[0] == 403
    assert request(server, url, cookie=a)[1]["minute"]["ai_summary"]["items"][0]["refs"] == [2]


@pytest.mark.parametrize("refs", [[], [0], [False], ["1"], [3]])
def test_invalid_refs(refs):
    with pytest.raises(ValueError):
        meeting_ai.validate({"items": [{"group": "할 일", "text": "제출", "refs": refs}]}, {1: "제출"}, False)
