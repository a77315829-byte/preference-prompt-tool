"""Owner-only writing pages and shortcuts to meeting rooms the account can open."""
import json
from uuid import UUID

import meeting_import
import team_minutes


class PageConflict(ValueError):
    pass


def handle(db, user_id, parts, body):
    with db.connect() as conn:
        if not parts and body is None:
            pages = conn.execute("""SELECT id,title,revision,updated_at FROM personal_pages
                WHERE owner_id=? ORDER BY updated_at DESC,rowid DESC""", (user_id,)).fetchall()
            placeholders = ','.join('?' for _ in team_minutes.MINUTES_TEAM_DOMAINS)
            teams = conn.execute(f"""SELECT t.code,t.name,t.domain_key,COUNT(n.id) AS minutes_count,
                COUNT(CASE WHEN COALESCE(json_extract(n.document_json,'$.parts[0]'),n.id)=n.id THEN 1 END) AS meeting_count
                FROM teams t LEFT JOIN team_minutes n ON n.team_code=t.code
                WHERE t.protected=1 AND t.domain_key IN ({placeholders})
                  AND (t.created_by=? OR EXISTS (SELECT 1 FROM team_members m WHERE m.code=t.code AND m.user_id=?))
                GROUP BY t.code ORDER BY t.name,t.code""", (*team_minutes.MINUTES_TEAM_DOMAINS, user_id, user_id)).fetchall()
            notes = conn.execute("""SELECT id,title,created_at,json_extract(document_json,'$.parts[0]') AS first_id
                                 FROM private_minutes WHERE owner_id=? ORDER BY rowid DESC""",
                                 (user_id,)).fetchall()
            preset = meeting_import.preset(conn, user_id)
            return {"pages": [dict(p) for p in pages], "teams": [dict(t) for t in teams],
                    "minutes": [dict(n) for n in notes], "settings": preset or meeting_import.DEFAULT,
                    "hasPreset": preset is not None}
        if parts == ["settings"] and body is not None:
            config = meeting_import.settings(body)
            conn.execute("INSERT INTO meeting_presets(owner_id,settings_json) VALUES(?,?) ON CONFLICT(owner_id) DO UPDATE SET settings_json=excluded.settings_json",
                         (user_id, json.dumps(config, ensure_ascii=False)))
            return {"settings": config}
        if parts == ["import"] and body is not None:
            conn.execute("BEGIN IMMEDIATE")
            return meeting_import.save(conn, user_id, body)
        if len(parts) >= 2 and parts[0] == "minutes":
            conn.execute("BEGIN" if body is None else "BEGIN IMMEDIATE")
            row = conn.execute("SELECT document_json FROM private_minutes WHERE id=? AND owner_id=?", (parts[1], user_id)).fetchone()
            if not row:
                raise LookupError("이 계정의 회의록을 찾을 수 없습니다.")
            return team_minutes.read_or_summarize(conn, json.loads(row[0]), parts[2:], body, private=True)
        if len(parts) not in (2, 3) or parts[0] != "pages" or (len(parts) == 3 and parts[2] != "delete"):
            raise LookupError("페이지를 찾을 수 없습니다.")
        page_id = str(UUID(parts[1]))
        if body is not None:
            conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id,title,body,revision,updated_at FROM personal_pages WHERE id=? AND owner_id=?",
                           (page_id, user_id)).fetchone()
        if body is None:
            if row is None or len(parts) != 2:
                raise LookupError("페이지를 찾을 수 없습니다.")
            return {"page": dict(row)}
        revision = body.get("revision")
        if type(revision) is not int or revision < 0:
            raise ValueError("저장 버전을 다시 확인해 주세요.")
        if row is None and (revision or len(parts) == 3):
            raise LookupError("페이지를 찾을 수 없습니다.")
        if len(parts) == 3:
            if row["revision"] != revision:
                raise PageConflict("다른 창에서 페이지가 바뀌었습니다. 최신본을 확인해 주세요.")
            conn.execute("DELETE FROM personal_pages WHERE id=? AND owner_id=?", (page_id, user_id))
            return {"deleted": True}
        title, content = body.get("title"), body.get("body")
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ValueError("제목은 1~120자로 입력해 주세요.")
        if not isinstance(content, str) or len(content) > 48_000:
            raise ValueError("본문은 48,000자까지 저장할 수 있습니다.")
        title = title.strip()
        if row is None:
            inserted = conn.execute("INSERT OR IGNORE INTO personal_pages(id,owner_id,title,body) VALUES(?,?,?,?)",
                                    (page_id, user_id, title, content))
            if not inserted.rowcount:
                raise LookupError("페이지를 찾을 수 없습니다.")
        elif row["title"] == title and row["body"] == content:
            return {"page": dict(row)}
        elif row["revision"] != revision:
            raise PageConflict("다른 창에서 페이지가 바뀌었습니다. 작성한 내용은 이 화면에 남아 있습니다.")
        else:
            conn.execute("""UPDATE personal_pages SET title=?,body=?,revision=revision+1,updated_at=CURRENT_TIMESTAMP
                            WHERE id=? AND owner_id=?""", (title, content, page_id, user_id))
        saved = conn.execute("SELECT id,title,body,revision,updated_at FROM personal_pages WHERE id=? AND owner_id=?",
                             (page_id, user_id)).fetchone()
        return {"page": dict(saved)}
