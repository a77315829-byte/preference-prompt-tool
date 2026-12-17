import json
from uuid import uuid4

import api_server
from tests.test_personal_prompts import request, signup
from tests.test_team import server


SOURCE = "학생팀은 금요일에 시연한다.\n\n민지가 배포를 맡는다.\n예산은 다음 회의에서 논의한다."
PROFILE = {"length": "short", "extractiveness": "fully", "topic": ""}


def join(base, code, cookie, domain="summarization_ko"):
    source = SOURCE if domain == "summarization_ko" else "We will demo on Friday. Mina will deploy. The budget is still undecided."
    status, data, _ = request(base, "/sessions", {"domainKey": domain, "sourceText": source,
                                                  "demoMode": True}, cookie)
    assert status == 201, data
    session = data["session"]
    while not session["done"]:
        status, data, _ = request(base, f"/sessions/{session['session_id']}/choices",
                                  {"pairId": session["pair"]["pair_id"], "chosen": "a"}, cookie)
        assert status == 200, data
        session = data["session"]
    assert request(base, f"/teams/{code}/members", {"sessionId": session["session_id"]}, cookie)[0] == 200


def create_team(base, cookie, domain="summarization_ko"):
    status, data, _ = request(base, "/teams", {"name": "회의록 검증", "domainKey": domain}, cookie)
    assert status == 201, data
    return data["team"]["code"]


def test_summary_teams_share_votes_across_languages(server):
    alice, bob = signup(server, "alice"), signup(server, "bobby")
    for original, other in [("summarization_ko", "summarization"), ("summarization", "summarization_ko")]:
        code = create_team(server, alice, original)
        join(server, code, alice, original)
        join(server, code, bob, other)
        path = f"/teams/{code}"
        info = request(server, path, cookie=bob)[1]["team"]
        assert info["domain_key"] == original and len(info["members"]) == 2
        for variant, key in [(info, original), (info["alternate_summary"], other)]:
            target = "한국어" if key == "summarization_ko" else "영어"
            assert target in variant["prompts"]["ko"]
            assert variant["exports_by_language"]["ko"]
        assert "length" in request(server, path + "/minutes", cookie=bob)[1]["basis"]["settings"]
        item = request(server, "/preferences", {"domainKey": other, "title": "요약", "prompt": "요약해 주세요."}, bob)[1]["preference"]
        status, result, _ = request(server, f"/preferences/{item['id']}/compare-team",
                                    {"revision": 1, "teamCode": code}, bob)
        assert status == 200, result
        assert result["comparison"]["domain_key"] == other
        join(server, code, bob, original)
        assert len(request(server, path, cookie=alice)[1]["team"]["members"]) == 2


def test_minutes_team_to_citation_and_access(server):
    alice, bob, outside = [signup(server, name) for name in ("alice", "bobby", "outsider")]
    code = create_team(server, alice)
    path = f"/teams/{code}/minutes"
    empty = request(server, path, cookie=alice)[1]["basis"]
    assert not empty["settings"]["length"]["agreed"]
    join(server, code, bob)
    basis = request(server, path, cookie=bob)[1]["basis"]
    assert basis["settings"]["length"]["agreed"]
    body = {"id": str(uuid4()), "title": "회의", "source": SOURCE, "url": "https://example.org/meeting",
            "profile": PROFILE, "basis": empty["token"]}
    assert request(server, path, body, alice)[0] == 409
    body["basis"] = basis["token"]
    for _ in range(2):
        status, saved, _ = request(server, path, body, alice)
        assert status == 200, saved
    assert request(server, path, {**body, "source": "다른 원문입니다."}, alice)[0] == 409
    assert len(request(server, path, cookie=bob)[1]["minutes"]) == 1
    note = path + "/" + body["id"]
    doc = request(server, note, cookie=bob)[1]["minute"]
    assert doc["basis"] == basis and [p["text"] for p in doc["paragraphs"]] == [s for s in SOURCE.splitlines() if s]
    assert doc["url"] == body["url"]
    picks = {"selected": ["1.1", "2.1", "3.1"]}
    assert request(server, note + "/request", picks, alice)[1]["status"] == "needs_resolution"
    draft = {"text": "민지가 배포를 맡는다. [근거 2]", **picks}
    assert request(server, note + "/summaries", draft, bob)[0] == 400
    fixed = {**picks, "resolution": "expand"}
    result = request(server, note + "/request", fixed, bob)[1]
    assert result["status"] == "ready" and result["effective_profile"]["length"] == "normal"
    assert '"paragraph": 2' in result["prompt"] and "[근거 1]" in result["prompt"]
    assert request(server, note + "/request", {"selected": ["99.1"]}, bob)[0] == 400
    for _ in range(2):
        assert request(server, note + "/summaries", {**draft, **fixed}, bob)[0] == 200
    rows = request(server, note, cookie=alice)[1]["summaries"]
    assert len(rows) == 1 and rows[0]["text"] == draft["text"] and rows[0]["selected"] == picks["selected"]
    assert request(server, path, cookie=bob)[1]["basis"] == basis
    for cookie, denial in [(outside, 403), (None, 401)]:
        for suffix, payload in [(path, None), (note, None), (note+"/request", picks), (note+"/summaries", draft), (path, body)]:
            status, response, _ = request(server, suffix, payload, cookie)
            assert status == denial and SOURCE not in str(response)
    other = f"/teams/{create_team(server, outside)}/minutes"
    assert request(server, other+"/"+body["id"], cookie=outside)[0] == 404
    assert request(server, other, {**body, "basis": empty["token"]}, outside)[0] == 409


def test_private_domains_stable_paragraphs_and_bad_inputs(server):
    user = signup(server, "alice")
    for code in (api_server.TEAMS.create("이전 공개 요약 팀", "summarization"),
                 api_server.TEAMS.create("이전 공개 코딩 팀", "coding"),
                 create_team(server, user, "email")):
        assert request(server, f"/teams/{code}/minutes", cookie=user)[0] == 403
    path = f"/teams/{create_team(server, user, 'summarization')}/minutes"
    token = request(server, path, cookie=user)[1]["basis"]["token"]
    body = {"basis": token, "source": "A decision was made.\nAnother paragraph. A decision was made.",
            "title": "Notes", "id": str(uuid4()), "profile": PROFILE}
    for invalid in [{"url": "javascript:garbage"}, {"url": "https://login@example.org"}, {"source": "a"*12001},
                    {"profile": {}}, {"title": ""}]:
        assert request(server, path, {**body, **invalid}, user)[0] == 400
    status, data, _ = request(server, path, body, user)
    assert status == 200 and data["minute"]["url"] == ""
    request_path = path + "/" + body["id"] + "/request"
    result = request(server, request_path, {"selected": ["2.2"]}, user)[1]
    evidence = json.loads(result["prompt"][result["prompt"].index("\n{\n"):])
    assert evidence["required_passages"] == [{"paragraph": 2, "text": "A decision was made."}]


def test_coding_team_shares_minutes_without_reusing_coding_preferences(server):
    from meeting_import import DEFAULT

    owner, member, outsider = [signup(server, name) for name in ("owner", "member", "outsider")]
    profile = {"language": "TypeScript", "framework": "React", "preferences": {
        "explanation": "brief", "comments": "essential", "structure": "compact", "output": "complete",
    }}
    status, created, _ = request(server, "/coding-work/teams", {"name": "개발팀", "profile": profile}, owner)
    assert status == 201
    code = created["team"]["code"]
    path = f"/teams/{code}/minutes"
    assert request(server, path, cookie=member)[0] == 403
    assert request(server, f"/coding-work/teams/{code}/join", {}, member)[0] == 200
    basis = request(server, path, cookie=owner)[1]["basis"]
    assert basis["settings"] == {}
    preset = {"length": "normal", "extractiveness": "high", "topic": "결정과 담당자"}
    update = {"basis": basis["token"], "profile": preset}
    assert request(server, path + "/basis", update, member)[0] == 403
    assert request(server, path + "/basis", update, outsider)[0] == 403
    status, updated, _ = request(server, path + "/basis", update, owner)
    assert status == 200
    latest = request(server, path, cookie=member)[1]
    assert latest["can_edit_basis"] is False and latest["basis"] == updated["basis"]
    assert {key: setting["value"] for key, setting in latest["basis"]["settings"].items()} == preset
    assert request(server, path + "/basis", update, owner)[0] == 409
    note_id = str(uuid4())
    body = {"id": note_id, "basis": latest["basis"]["token"], "title": "시연 회의", "source": SOURCE}
    assert request(server, path, body, member)[0] == 200
    note = path + "/" + note_id
    stored = request(server, note, cookie=member)[1]["minute"]
    assert stored["source"] == SOURCE and stored["domain"] == "summarization_ko" and stored["profile"] == preset
    assert "[근거 1]" in request(server, note + "/request", {"selected": ["1.1"]}, member)[1]["prompt"]
    assert request(server, note, cookie=outsider)[0] == 403
    imported_id = str(uuid4())
    imported = {"id": imported_id, "team": code, "title": "가져온 회의", "source": SOURCE, "settings": DEFAULT}
    assert request(server, "/my-space/import", imported, outsider)[0] == 403
    assert request(server, "/my-space/import", imported, member)[1]["ids"] == [imported_id]
    assert request(server, path + "/" + imported_id, cookie=owner)[1]["minute"]["profile"] == preset
    assert request(server, "/my-space", cookie=member)[1]["teams"][0]["minutes_count"] == 2
    assert request(server, "/my-space", cookie=outsider)[1]["teams"] == []
    changed = {**preset, "length": "long"}
    assert request(server, path + "/basis", {"basis": latest["basis"]["token"], "profile": changed}, owner)[0] == 200
    assert request(server, note, cookie=member)[1]["minute"]["profile"] == preset
    assert request(server, path, body, member)[1]["minute"]["profile"] == preset
    assert request(server, path, {**body, "id": str(uuid4())}, member)[0] == 409


def test_previous_db_migrates_and_minutes_survive_backup_restore(tmp_path, monkeypatch):
    import app_db
    import team_minutes
    from auth import AuthService
    from scripts.storage_snapshot import backup, restore
    from team import TeamStore

    path = tmp_path / "original" / "app.db"
    with monkeypatch.context() as old:
        old.setattr(app_db, "MIGRATIONS", app_db.MIGRATIONS[:14])
        old_db = app_db.Database(path)
        owner, _ = AuthService(old_db).signup("owner", "owner-password-123")
        code = TeamStore(old_db).create("이전 팀", "summarization_ko", owner.id)
    db = app_db.Database(path)
    basis = team_minutes.handle(db, code, owner.id, [], None)["basis"]
    note_id = str(uuid4())
    team_minutes.handle(db, code, owner.id, [], {"basis": basis["token"], "source": SOURCE, "title": "복원할 기록",
                                                 "profile": PROFILE, "id": note_id})
    body = {"selected": ["2.1"], "text": "민지가 배포를 맡는다. [근거 2]"}
    team_minutes.handle(db, code, owner.id, [note_id, "summaries"], body)
    snapshot = tmp_path / "snapshot"
    manifest = backup(path, snapshot)
    counts = manifest["database"]["table_rows"]
    assert counts["team_minutes"] == counts["minute_summaries"] == 1
    target = app_db.Database(restore(snapshot, tmp_path / "restored")["database"])
    reopened = team_minutes.handle(target, code, owner.id, [note_id], None)
    assert reopened["minute"]["paragraphs"][1]["text"] == "민지가 배포를 맡는다."
    assert reopened["summaries"][0]["text"] == body["text"]
