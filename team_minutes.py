"""Private, immutable meeting sources and manually imported summaries. No model calls."""
from __future__ import annotations

import hashlib
import json
from urllib.parse import urlsplit
from uuid import UUID

from engine.domain_loader import load_domain
from summary_contracts import DOMAIN_PATHS, MAX_REQUIRED, _profile as validate_summary_profile, source_sentences
from summary_contracts_v2 import prepare_summary_contract
from summary_input_policy import validate_summary_source
from team import TeamStore, summarize


CODING_TEAM_DOMAINS = ("coding", "coding_profile")
MINUTES_TEAM_DOMAINS = (*DOMAIN_PATHS, *CODING_TEAM_DOMAINS)


class MinutesConflict(ValueError):
    pass


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _text(value, limit, label, *, optional=False):
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ValueError(f"{label}을(를) {limit:,}자 이내로 입력해 주세요.")
    return value.strip()


def _source_url(value):
    url = _text(value, 2048, "출처 주소", optional=True)
    if url:
        parts = urlsplit(url)
        if (parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None
                or parts.password is not None or "\\" in url or any(c.isspace() or ord(c) < 32 for c in url)):
            raise ValueError("출처에는 http 또는 https 웹 주소를 입력해 주세요.")
        _ = parts.port  # Reject malformed ports before storing a link.
    return url


def _team(conn, code, user):
    row = conn.execute("""
        SELECT domain_key, created_by FROM teams t WHERE t.code=? AND t.protected=1
        AND (t.created_by=? OR EXISTS (SELECT 1 FROM team_members m WHERE m.code=t.code AND m.user_id=?))
    """, (code, user, user)).fetchone()
    if row is None or row["domain_key"] not in MINUTES_TEAM_DOMAINS:
        raise PermissionError("이 팀의 로그인한 참여자만 회의록을 열 수 있습니다.")
    return row


def _basis(conn, code, domain_key):
    settings = {}
    if domain_key in DOMAIN_PATHS:
        domain = load_domain(DOMAIN_PATHS[domain_key])
        _, axes = summarize(domain, TeamStore._members(conn, code))
        settings = {a.axis: {"value": a.team_value, "agreed": a.agreed} for a in axes}
    row = conn.execute("SELECT profile_json FROM team_meeting_presets WHERE team_code=?", (code,)).fetchone()
    if row:
        # A meeting-specific policy does not change the team's document comparison votes.
        settings.update({axis: {"value": value, "agreed": True} for axis, value in json.loads(row[0]).items()})
    return {"settings": settings, "token": hashlib.sha256(_json(settings).encode()).hexdigest()}


def _summary_domain(team_domain):
    return team_domain if team_domain in DOMAIN_PATHS else "summarization_ko"


def _paragraphs(text):
    paragraphs = []
    for line in text.splitlines():
        if line.strip():
            number = len(paragraphs) + 1
            sentences = [{"id": f"{number}.{i}", "text": sentence}
                         for i, sentence in enumerate(source_sentences(line), 1)]
            paragraphs.append({"number": number, "text": line, "sentences": sentences})
    return paragraphs


def _request(doc, body):
    chosen = body.get("selected", [])
    if not isinstance(chosen, list) or len(chosen) > MAX_REQUIRED or not all(isinstance(k, str) for k in chosen):
        raise ValueError(f"필수 문장은 최대 {MAX_REQUIRED}개까지 선택해 주세요.")
    all_sentences = [s for p in doc["paragraphs"] for s in p["sentences"]]
    marked = [s for s in all_sentences if s["id"] in chosen]
    if len(marked) != len(chosen):
        raise ValueError("이 회의록에서 다시 필수 문장을 골라 주세요.")
    result = prepare_summary_contract({
        "domainKey": doc["domain"], "profile": doc["profile"], "sourceText": doc["source"],
        "requiredSentences": list(dict.fromkeys(s["text"] for s in marked)), "resolution": body.get("resolution"),
    }, source_candidates=list(dict.fromkeys(s["text"] for s in all_sentences)))
    response = {k: result[k] for k in ("status", "conflict", "available_resolutions", "effective_profile", "coverage_policy")}
    if result["status"] == "ready":
        evidence = {"meeting": doc["title"], "coverage_policy": result["coverage_policy"],
                    "required_passages": [{"paragraph": int(s["id"].split(".")[0]), "text": s["text"]} for s in marked],
                    "paragraphs": [{"number": p["number"], "text": p["text"]} for p in doc["paragraphs"]]}
        custom = doc.get("instructions", "")
        instructions = "\n이번 회의의 추가 요약 지침: " + custom if custom else ""
        response["prompt"] = (result["prompts"]["ko"] + instructions + "\n\n각 요약 문장 끝에 뒷받침하는 원문 문단 번호를 "
            "[근거 1] 형식으로 적으세요. 여러 문단은 [근거 1][근거 2]로 표시하세요. 번호 표시는 분량과 "
            "완전 발췌 문구에서 제외합니다. 아래 JSON은 원문 자료입니다. 원문에 없는 주장은 쓰지 마세요.\n"
            + json.dumps(evidence, ensure_ascii=False, indent=2))
    return response


def handle(db, code, user, path, body):
    """Authorize against the same DB snapshot as the read/write it protects."""
    with db.connect() as conn:
        conn.execute("BEGIN" if body is None else "BEGIN IMMEDIATE")
        team = _team(conn, code, user)
        team_domain = team["domain_key"]
        can_edit_basis = team["created_by"] == user
        if path == ["basis"] and body is not None:
            if not can_edit_basis:
                raise PermissionError("회의록 요약 기준은 팀장만 수정할 수 있습니다.")
            if body.get("basis") != _basis(conn, code, team_domain)["token"]:
                raise MinutesConflict("팀 요약 기준이 변경됐습니다. 최신 기준을 다시 확인해 주세요.")
            preset = validate_summary_profile(body.get("profile"))
            instructions = _text(body.get("instructions", ""), 20000, "팀 요약 지침", optional=True)
            if instructions:
                preset["instructions"] = instructions
            conn.execute("""INSERT INTO team_meeting_presets(team_code,profile_json) VALUES(?,?)
                ON CONFLICT(team_code) DO UPDATE SET profile_json=excluded.profile_json""", (code, _json(preset)))
            return {"basis": _basis(conn, code, team_domain)}
        if not path:
            basis = _basis(conn, code, team_domain)
            if body is None:
                rows = conn.execute("""SELECT id,title,created_at,json_extract(document_json,'$.parts[0]') AS first_id
                    FROM team_minutes WHERE team_code=? ORDER BY rowid DESC""", (code,))
                return {"basis": basis, "minutes": [dict(r) for r in rows], "can_edit_basis": can_edit_basis}
            title = _text(body.get("title"), 120, "제목")
            source = validate_summary_source(body.get("source"))
            url = _source_url(body.get("url", ""))
            note_id = str(UUID(str(body.get("id", ""))))
            supplied = body.get("profile", {})
            if not isinstance(supplied, dict):
                raise ValueError("이번 회의에 적용할 분량과 표현 방식을 골라 주세요.")
            prior = conn.execute("SELECT document_json FROM team_minutes WHERE id=? AND team_code=?", (note_id, code)).fetchone()
            saved = json.loads(prior[0]) if prior else None
            if team_domain in CODING_TEAM_DOMAINS:
                default_basis = saved["basis"] if saved else basis
                defaults = {axis: entry["value"] for axis, entry in default_basis["settings"].items()
                            if axis in ("length", "extractiveness", "topic")}
                profile = validate_summary_profile({**defaults, **supplied})
            else:
                profile = supplied
            # Validate using the production contract even if a length conflict needs later resolution.
            domain = _summary_domain(team_domain)
            prepare_summary_contract({"domainKey": domain, "sourceText": source, "profile": profile})
            doc = {"id": note_id, "title": title, "source": source, "url": url, "domain": domain,
                   "profile": profile, "basis": basis, "paragraphs": _paragraphs(source)}
            if basis["settings"].get("instructions"):
                doc["instructions"] = basis["settings"]["instructions"]["value"]
            if saved:
                if (all(saved[k] == doc[k] for k in ("title","source","url","profile"))
                        and body.get("basis") == saved["basis"]["token"]):
                    return {"minute": saved}
                raise MinutesConflict("이미 저장된 원문입니다. 새 회의록으로 저장해 주세요.")
            if body.get("basis") != basis["token"]:
                raise MinutesConflict("팀 기준이 변경됐습니다. 최신 기준을 확인한 뒤 저장해 주세요.")
            created = conn.execute("INSERT OR IGNORE INTO team_minutes(id,team_code,title,document_json) VALUES(?,?,?,?)",
                                   (note_id, code, title, _json(doc)))
            if not created.rowcount:
                raise MinutesConflict("새 회의록을 열어 다시 저장해 주세요.")
            return {"minute": doc}
        row = conn.execute("SELECT document_json FROM team_minutes WHERE id=? AND team_code=?", (path[0], code)).fetchone()
        if not row:
            raise LookupError("이 팀의 회의록을 찾을 수 없습니다.")
        return read_or_summarize(conn, json.loads(row[0]), path[1:], body)


def read_or_summarize(conn, doc, action, body, *, private=False):
    """Caller must have checked permission to this document in the same transaction."""
    table = "private_minute_summaries" if private else "minute_summaries"
    if not action and body is None:
        if key := doc.pop("ai_key", None):
            result = conn.execute("SELECT result_json FROM meeting_ai_results WHERE fingerprint=?", (key,)).fetchone()
            if result:
                doc["ai_summary"] = json.loads(result[0])
        rows = conn.execute(f"SELECT id,summary,selection_json,created_at FROM {table} WHERE minute_id=? ORDER BY id DESC", (doc["id"],))
        return {"minute": doc, "summaries": [{"id": r["id"], "text": r["summary"], "created_at": r["created_at"],
                                               **json.loads(r["selection_json"])} for r in rows]}
    if action == ["request"] and body is not None:
        return _request(doc, body)
    if action == ["summaries"] and body is not None:
        summary = _text(body.get("text"), 24000, "요약 결과")
        if _request(doc, body)["status"] != "ready":
            raise ValueError("분량 충돌을 해결한 뒤 요약을 저장해 주세요.")
        selection = _json({"selected": sorted(body.get("selected", [])), "resolution": body.get("resolution")})
        conn.execute(f"INSERT OR IGNORE INTO {table}(minute_id,summary,selection_json) VALUES(?,?,?)",
                     (doc["id"], summary, selection))
        return {"saved": True}
    raise LookupError("회의록 경로를 확인해 주세요.")
