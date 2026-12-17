"""Import an exported transcript into a permission-checked, linkable meeting archive."""
import hashlib
import json
from uuid import UUID, uuid5

import team_minutes as minutes
from summary_input_policy import MAX_SOURCE_CHARS


DEFAULT = {"length": "normal", "extractiveness": "high", "topic": "결정, 담당자, 기한", "instructions": ""}
MAX_TRANSCRIPT = 48_000


def settings(body):
    if not isinstance(body, dict):
        raise ValueError("요약 기준을 확인해 주세요.")
    length, wording = body.get("length"), body.get("extractiveness")
    if length not in ("short", "normal", "long") or wording not in ("normal", "high", "fully"):
        raise ValueError("분량과 표현 방식을 골라 주세요.")
    return {"length": length, "extractiveness": wording,
            "topic": minutes._text(body.get("topic", ""), 300, "우선 주제", optional=True),
            "instructions": minutes._text(body.get("instructions", ""), 20000, "추가 지침", optional=True)}


def preset(conn, user):
    row = conn.execute("SELECT settings_json FROM meeting_presets WHERE owner_id=?", (user,)).fetchone()
    return json.loads(row[0]) if row else None


def sections(source):
    # Preserve every non-blank passage. Prefer a complete line, then a word boundary.
    parts = []
    while len(source) > MAX_SOURCE_CHARS:
        cut = source.rfind("\n", 0, MAX_SOURCE_CHARS) + 1
        if cut == 0:
            cut = source.rfind(" ", 0, MAX_SOURCE_CHARS) + 1 or MAX_SOURCE_CHARS
        parts.append(source[:cut])
        source = source[cut:]
    parts.append(source)
    if any(not part.strip() for part in parts):
        raise ValueError("빈 구간이 너무 깁니다. 반복된 공백을 줄인 뒤 다시 가져와 주세요.")
    return parts


def save(conn, user, body):
    source = body.get("source")
    if not isinstance(source, str) or not source.strip() or len(source) > MAX_TRANSCRIPT or "\x00" in source:
        raise ValueError("회의 기록은 비어 있지 않은 텍스트로 최대 48,000자까지 가져올 수 있습니다.")
    title = minutes._text(body.get("title"), 120, "제목")
    identifier = UUID(str(body.get("id", "")))
    code = minutes._text(body.get("team", ""), 100, "팀 코드", optional=True)
    team_domain = minutes._team(conn, code, user)["domain_key"] if code else None
    domain = minutes._summary_domain(team_domain)
    # Only private imports can opt out of personal settings. Never bypass a team basis.
    use_default = not code and body.get("summaryMode") == "default"
    config = dict(DEFAULT) if use_default else settings(body.get("settings"))
    table, field, owner = ("team_minutes", "team_code", code) if code else ("private_minutes", "owner_id", user)
    identity = [user, title, source, config]
    if use_default:
        identity.append("default")
    digest = hashlib.sha256(minutes._json(identity).encode()).hexdigest()
    batch = sections(source)
    ids = [str(identifier) if i == 0 else str(uuid5(identifier, str(i))) for i in range(len(batch))]
    existing = conn.execute(f"SELECT document_json FROM {table} WHERE id=? AND {field}=?", (ids[0], owner)).fetchone()
    if existing:
        if json.loads(existing[0]).get("import_digest") == digest:
            return {"ids": ids}
        raise minutes.MinutesConflict("같은 가져오기 요청의 내용이 달라졌습니다. 새로 시도해 주세요.")
    basis = minutes._basis(conn, code, team_domain) if code else {"settings": {}}
    if code and "basis" in body and body["basis"] != basis["token"]:
        raise minutes.MinutesConflict("팀 기준이 바뀌었습니다. 원문을 복사해 두고 새로고침한 뒤 확인해 주세요.")
    instructions = basis["settings"].get("instructions", {}).get("value", "") or config["instructions"]
    profile = {axis: config[axis] for axis in ("length", "extractiveness", "topic")}
    for axis in ("length", "extractiveness", "topic"):
        agreed = basis["settings"].get(axis, {})
        if agreed.get("agreed"):
            profile[axis] = agreed["value"]
    for i, (note_id, part) in enumerate(zip(ids, batch)):
        suffix = f" ({i+1}/{len(batch)})" if len(batch) > 1 else ""
        name = title[:120-len(suffix)] + suffix
        paragraphs = minutes._paragraphs(part)
        doc = {"id": note_id, "title": name, "source": part, "url": "", "domain": domain,
               "basis": basis, "profile": profile, "instructions": instructions, "paragraphs": paragraphs,
               "parts": ids, "import_digest": digest}
        if use_default:
            doc["summary_mode"] = "default"
        created = conn.execute(f"INSERT OR IGNORE INTO {table}(id,{field},title,document_json) VALUES(?,?,?,?)",
                               (note_id, owner, name, minutes._json(doc)))
        if not created.rowcount:
            raise minutes.MinutesConflict("가져오기 번호가 겹쳤습니다. 새로 시도해 주세요.")
    return {"ids": ids}
