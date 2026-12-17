"""앱이 쓰는 SQLite 데이터베이스 하나 (사용자 · 세션 · 작업 공간 프로젝트).

Streamlit 을 import 하지 않는다 (`budget.py`, `team.py` 와 같은 층).

**왜 SQLite 인가.** 프로젝트 규칙이 "DB는 SQLite 또는 JSON 파일, 서버형 DB 는
쓰지 않는다"이고, 표준 라이브러리라 의존성이 늘지 않는다. 팀원이 따로 DB 서버를
띄울 필요도 없다. 공개 배포에서 디스크가 재시작마다 지워지는 환경이면 이 파일도
지워진다 - 그때는 이 모듈과 저장소 클래스만 외부 DB 로 바꾼다. 다른 코드는
`Database.connect()` 만 쓴다.

스키마 변경은 `PRAGMA user_version` 으로 순서대로 올린다. 이미 있는 DB 에는 그
뒤의 단계만 적용된다.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "app.db"

# 순서대로 적용한다. 이미 적용된 단계는 고치지 말고 새 단계를 덧붙인다.
MIGRATIONS: list[str] = [
    # 1: 사용자와 세션
    """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    );
    CREATE INDEX sessions_user ON sessions(user_id);
    """,
    # 2: 작업 공간 프로젝트와 버전. 버전은 덧붙이기만 한다 (덮어쓰지 않는다).
    """
    CREATE TABLE workspace_projects (
        id TEXT PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX workspace_projects_owner ON workspace_projects(owner_id, updated_at);
    CREATE TABLE workspace_versions (
        project_id TEXT NOT NULL REFERENCES workspace_projects(id) ON DELETE CASCADE,
        version INTEGER NOT NULL,
        saved_at TEXT NOT NULL,
        label TEXT NOT NULL,
        project_json TEXT NOT NULL,
        PRIMARY KEY (project_id, version)
    );
    """,
    # 3: 프로젝트 단위 공유와 자동 저장.
    # - members: 소유자가 다른 사용자에게 준 권한 (viewer 보기 / editor 편집).
    # - drafts: 사용자마다 프로젝트마다 하나. 덮어쓰는 작업 중 사본이고, 버전이 아니다.
    """
    CREATE TABLE workspace_members (
        project_id TEXT NOT NULL REFERENCES workspace_projects(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('viewer', 'editor')),
        added_at TEXT NOT NULL,
        PRIMARY KEY (project_id, user_id)
    );
    CREATE INDEX workspace_members_user ON workspace_members(user_id);
    CREATE TABLE workspace_drafts (
        project_id TEXT NOT NULL REFERENCES workspace_projects(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        saved_at TEXT NOT NULL,
        base_version INTEGER NOT NULL,
        project_json TEXT NOT NULL,
        PRIMARY KEY (project_id, user_id)
    );
    """,
    # 4: 하루 사용량(재시작해도 남는다)과 팀. 메모리에 있던 것을 옮겼다.
    # - usage: subject 는 "user:<id>" 또는 "anon"(로그인 안 한 방문자 전체가 한 몫).
    # - team_members.member_key: 로그인한 사람은 "user:<id>", 아니면 "name:<소문자 이름>".
    """
    CREATE TABLE usage (
        day TEXT NOT NULL,
        kind TEXT NOT NULL,
        subject TEXT NOT NULL,
        count INTEGER NOT NULL,
        PRIMARY KEY (day, kind, subject)
    );
    CREATE TABLE teams (
        code TEXT PRIMARY KEY,
        domain_key TEXT NOT NULL,
        created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE team_members (
        code TEXT NOT NULL REFERENCES teams(code) ON DELETE CASCADE,
        member_key TEXT NOT NULL,
        name TEXT NOT NULL,
        user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
        history_json TEXT NOT NULL,
        joined_at TEXT NOT NULL,
        PRIMARY KEY (code, member_key)
    );
    """,
    # 5: 비교를 시작하기 전에 만드는 팀의 표시 이름. 기존 팀은 코드로 표시한다.
    """
    ALTER TABLE teams ADD COLUMN name TEXT NOT NULL DEFAULT '';
    """,
    # 6: 개인별 요약·코딩 프롬프트 보관함. 원문이나 새 작업 자료는 저장하지 않는다.
    """
    CREATE TABLE personal_prompts (
        id TEXT PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        domain_key TEXT NOT NULL,
        prompt TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        revision INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX personal_prompts_owner ON personal_prompts(owner_id, updated_at);
    """,
    # 7: 작업용 지침을 저장할 때 선택한 출처의 스냅샷. 기존 항목은 기록 없음(NULL).
    """
    ALTER TABLE personal_prompts ADD COLUMN provenance_json TEXT;
    """,
    # 8: 직접 선택한 개발 환경·선호. 기존 React 비교 지침과 별도로 기록한다.
    """
    ALTER TABLE personal_prompts ADD COLUMN coding_profile_json TEXT;
    """,
    # 9: 명시적으로 저장·공유하는 인수인계 작업과 변경 전 버전.
    """
    CREATE TABLE handoffs (
        id TEXT PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        recipient_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        recipient_from_revision INTEGER NOT NULL DEFAULT 0,
        title TEXT NOT NULL,
        body_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','shared','active','done')),
        revision INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX handoffs_owner ON handoffs(owner_id, updated_at);
    CREATE INDEX handoffs_recipient ON handoffs(recipient_id, updated_at);
    CREATE TABLE handoff_versions (
        handoff_id TEXT NOT NULL REFERENCES handoffs(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL,
        actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        event TEXT NOT NULL,
        snapshot_json TEXT NOT NULL,
        saved_at TEXT NOT NULL,
        PRIMARY KEY (handoff_id, revision)
    );
    """,
    # 10: 인수인계 첨부 원본. 버전에는 메타데이터만 남기며 계정 삭제 시 함께 삭제한다.
    """
    CREATE TABLE handoff_files (
        id TEXT PRIMARY KEY,
        handoff_id TEXT NOT NULL REFERENCES handoffs(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        content_type TEXT NOT NULL,
        size INTEGER NOT NULL,
        data BLOB NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX handoff_files_work ON handoff_files(handoff_id);
    """,
    # 11: 계정별 개선 작업 복구. 완료 결과를 명시적 보관 전에도 7일간 유지한다.
    """
    CREATE TABLE coding_optimization_jobs (
        id TEXT PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at REAL NOT NULL,
        job_json TEXT NOT NULL
    );
    CREATE INDEX coding_jobs_owner ON coding_optimization_jobs(owner_id, expires_at);
    """,
    # 12: 팀 초대 유효 기간. 기존 초대에는 일주일의 전환 기간을 둔다.
    """
    ALTER TABLE teams ADD COLUMN invite_until REAL NOT NULL DEFAULT 0;
    UPDATE teams SET invite_until = CAST(strftime('%s','now') AS REAL) + 604800;
    """,
    # 13: 만든 계정이 삭제돼도 비공개 팀이 익명 공개 팀으로 바뀌지 않게 한다.
    """
    ALTER TABLE teams ADD COLUMN protected INTEGER NOT NULL DEFAULT 0;
    UPDATE teams SET protected = 1 WHERE created_by IS NOT NULL;
    """,
    # 14: 새 코딩 팀 기준과 계정별 실제 작업 비교. 기존 선택 기록은 변환하지 않는다.
    """
    CREATE TABLE coding_team_guides (
        code TEXT PRIMARY KEY REFERENCES teams(code) ON DELETE CASCADE,
        revision INTEGER NOT NULL DEFAULT 1,
        profile_json TEXT NOT NULL,
        rules_json TEXT NOT NULL
    );
    CREATE TABLE coding_work_trials (
        id TEXT PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL DEFAULT 1,
        record_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX coding_trials_owner ON coding_work_trials(owner_id, updated_at);
    """,
    # 15: Explicitly saved private team minutes. Each source is an immutable snapshot.
    """
    CREATE TABLE team_minutes (
        id TEXT PRIMARY KEY,
        team_code TEXT NOT NULL REFERENCES teams(code) ON DELETE CASCADE,
        title TEXT NOT NULL,
        document_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX minutes_by_team ON team_minutes(team_code, created_at);
    CREATE TABLE minute_summaries (
        id INTEGER PRIMARY KEY,
        minute_id TEXT NOT NULL REFERENCES team_minutes(id) ON DELETE CASCADE,
        summary TEXT NOT NULL,
        selection_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(minute_id, summary, selection_json)
    );
    """,
    # 16: Account-owned writing pages. Team minutes retain their own access rules.
    """
    CREATE TABLE personal_pages (
        id TEXT PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX pages_by_owner ON personal_pages(owner_id, updated_at DESC);
    """,
    # 17: Personal meeting sources, their saved summaries and reusable import settings.
    """
    CREATE TABLE private_minutes (
        id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL, document_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX private_minutes_owner ON private_minutes(owner_id,created_at);
    CREATE TABLE private_minute_summaries (
        id INTEGER PRIMARY KEY, minute_id TEXT NOT NULL REFERENCES private_minutes(id) ON DELETE CASCADE,
        summary TEXT NOT NULL, selection_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(minute_id,summary,selection_json)
    );
    CREATE TABLE meeting_presets (
        owner_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, settings_json TEXT NOT NULL
    );
    """,
    # 18: Shared summary defaults for coding teams.
    """
    CREATE TABLE team_meeting_presets (
        team_code TEXT PRIMARY KEY REFERENCES teams(code) ON DELETE CASCADE,
        profile_json TEXT NOT NULL
    );
    """,
    # 19: Scope the meeting cache to one team or one personal archive.
    """
    CREATE TABLE meeting_ai_results (
        fingerprint TEXT PRIMARY KEY,
        team_code TEXT REFERENCES teams(code) ON DELETE CASCADE,
        owner_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
        result_json TEXT NOT NULL,
        CHECK ((team_code IS NULL) != (owner_id IS NULL))
    );
    """,
]


class Database:
    def __init__(self, path: Path | str = DEFAULT_PATH) -> None:
        self.path = Path(path)
        self._migrated = False

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def migrate(self) -> None:
        conn = self._open()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            current = conn.execute("PRAGMA user_version").fetchone()[0]
            for number, script in enumerate(MIGRATIONS[current:], start=current + 1):
                with conn:
                    conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
        finally:
            conn.close()
        self._migrated = True

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """연결 하나를 열고, 블록이 끝나면 커밋하고 닫는다. 예외면 되돌린다.

        요청마다 새 연결을 연다 - 스레드 서버에서 연결을 공유하지 않으려는 것이고,
        SQLite 연결은 싸다."""
        if not self._migrated:
            self.migrate()
        conn = self._open()
        try:
            with conn:
                yield conn
        finally:
            conn.close()
