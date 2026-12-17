from uuid import uuid4

from meeting_import import DEFAULT
from tests.test_personal_prompts import request, signup
from tests.test_team import server
from tests.test_team_minutes import create_team, join


def test_private_pages_and_meeting_import(server):
    owner, other = [signup(server, n) for n in ("owner", "other")]
    root = "/my-space"
    assert request(server, root)[0] == 401
    path = root + "/pages/" + str(uuid4())
    page = {"title": "회의 준비", "body": "초안", "revision": 0}
    assert request(server, path, page, owner)[1]["page"]["revision"] == 1
    assert request(server, path, {**page, "revision": 1, "body": "수정본"}, owner)[1]["page"]["revision"] == 2
    assert request(server, path, {**page, "revision": 1, "body": "오래된 변경"}, owner)[0] == 409
    assert request(server, path, cookie=other)[0] == request(server, path, page, other)[0] == 404
    config = {**DEFAULT, "topic": "기한", "instructions": "담당자는 원문 표기를 유지한다."}
    assert request(server, root + "/settings", config, owner)[1]["settings"] == config
    body = {"id": str(uuid4()), "title": "디자인 검토", "settings": config, "source": "인사말.\n지난 회의 소개.\n민지가 금요일까지 마친다."}
    for _ in range(2):
        assert request(server, root + "/import", body, owner)[1]["ids"] == [body["id"]]
    assert request(server, root + "/import", {**body, "source": "다른 파일."}, owner)[0] == 409
    note = root + "/minutes/" + body["id"]
    archive = request(server, note, cookie=owner)[1]["minute"]
    assert archive["source"] == body["source"]
    assert "excerpt" not in archive and "ai_summary" not in archive
    assert config["instructions"] in request(server, note + "/request", {}, owner)[1]["prompt"]
    assert request(server, note + "/summaries", {"text": "민지가 금요일까지 마친다. [근거 3]"}, owner)[0] == 200
    for suffix, payload in [("", None), ("/request", {}), ("/summaries", {"text": "수정"})]:
        assert request(server, note+suffix, payload, other)[0] == 404
    assert len(request(server, root, cookie=owner)[1]["minutes"]) == 1
    other_space = request(server, root, cookie=other)[1]
    assert not other_space["minutes"] and not other_space["pages"] and other_space["settings"] == DEFAULT


def test_team_import_batch_and_permissions(server):
    owner, member, outsider = [signup(server, n) for n in ("owner", "member", "other")]
    team = create_team(server, owner)
    join(server, team, member)
    # Exactly 12,000 code points including the newline in the first section.
    source = ("가" * 11998 + ".\n") + "둘째 문단입니다."
    body = {"id": str(uuid4()), "team": team, "title": "회의", "source": source, "settings": DEFAULT}
    assert request(server, "/my-space/import", body, outsider)[0] == 403
    ids = request(server, "/my-space/import", body, owner)[1]["ids"]
    assert len(ids) == 2 and request(server, "/my-space/import", body, owner)[1]["ids"] == ids
    space = request(server, "/my-space", cookie=member)[1]
    assert space["teams"][0]["minutes_count"] == 2 and not space["minutes"]
    base = "/teams/" + team + "/minutes/"
    docs = [request(server, base+key, cookie=member)[1]["minute"] for key in ids]
    assert "".join(d["source"] for d in docs) == source
    assert all(d["parts"] == ids and d["profile"]["length"] == d["basis"]["settings"]["length"]["value"] for d in docs)
    assert request(server, base+ids[1], cookie=outsider)[0] == 403
    assert not request(server, "/my-space", cookie=outsider)[1]["teams"]
    assert request(server, "/my-space/import", {**body, "id": str(uuid4()), "source": "x"*48001}, owner)[0] == 400
    assert len(request(server, base[:-1], cookie=owner)[1]["minutes"]) == 2
