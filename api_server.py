"""React UI가 사용할 수 있는 최소 JSON API.

기존 ``service.py``를 그대로 감싸기만 합니다. API 키가 없는 로컬 실행에서는
항상 demo_mode=True로 호출하면 되므로, Streamlit 기능과 엔진을 분리한 채
프론트에서도 같은 A/B 비교 루프를 사용할 수 있습니다.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
from dataclasses import asdict, replace
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from dotenv import load_dotenv

from agents.prompt_polish import checklist as polish_checklist
from agents.prompt_polish import polish as polish_prompt

import service
import team
import template_library
from personal_prompts import PersonalPromptStore, PromptConflict, expected_revision
from coding_instructions import build_coding_instructions
from coding_team_guides import CodingTeamGuides, DOMAIN as CODING_TEAM_DOMAIN, fingerprint
from coding_work_trials import CodingWorkTrials
from coding_work_exports import export_preview
from coding_examples import build_coding_examples
from coding_elicitation import build_coding_elicitation, build_adaptive_coding_elicitation
from coding_optimization_jobs import CodingOptimizationJobs
from fastapi_optimization import MAX_MODEL_CALLS as FASTAPI_GEPA_CALL_LIMIT, optimize_fastapi
from coding_gepa import coding_draft, coding_optimization_kind, optimize_coding
from coding_answer_review import inspect_answer
from coding_environments import ENVIRONMENTS
from web_coding_evaluation import available as web_gepa_available
from handoffs import HandoffStore, HandoffConflict
import team_minutes
import personal_space
import meeting_ai
from handoff_files import MAX_UPLOAD_JSON
from preference_comparison import compare_preferences, compose_task_prompt, team_basis
from saved_preference_remix import remix_saved_prompt
from saved_preference_restore import restore_saved_prompt
from app_db import Database
from auth import AuthError, AuthService, TooManyAttempts, User
from budget import DailyBudget  # noqa: F401 - 테스트가 상한 자리에 끼워 넣는다
from quota import ANON, Quota, subject_for
from prompt_workspace import builder as ws_builder
from prompt_workspace import exports as ws_exports
from prompt_workspace import requirements as ws_requirements
from prompt_workspace import questions as ws_questions
from prompt_workspace import runner as ws_runner
from prompt_workspace import suggest as ws_suggest
from prompt_workspace.store import ProjectStore
from prompt_workspace.examples import synthetic_cost as ws_sample
from prompt_workspace.models import new_project, status as ws_status, validate_project

load_dotenv()

ROOT = Path(__file__).resolve().parent
HOST = os.environ.get("PPT_API_HOST", "127.0.0.1")
PORT = int(os.environ.get("PPT_API_PORT", "8000"))
# 후보 생성 모델. 근거는 app.py 의 MODEL 주석(같은 실측).
DEFAULT_MODEL = os.environ.get("PPT_MODEL", "openai/gpt-4o-mini")
# 코딩만 별도 경로를 사용한다. PPT_MODEL을 직접 지정한 기존 설치는 그 설정을
# 유지하고, 기본 설정에서는 저렴한 모델로 시작해 검사 실패 시에만 상위 모델을 쓴다.
CODING_MODEL = os.environ.get("PPT_CODING_MODEL") or (
    DEFAULT_MODEL if "PPT_MODEL" in os.environ else "openai/gpt-6-luna"
)
CODING_ESCALATION_MODEL = os.environ.get("PPT_CODING_ESCALATION_MODEL")
if CODING_ESCALATION_MODEL is None:
    CODING_ESCALATION_MODEL = (
        "openai/gpt-6.1-sol" if CODING_MODEL == "openai/gpt-6-luna" else None
    )
else:
    CODING_ESCALATION_MODEL = CODING_ESCALATION_MODEL.strip() or None
# 작업 공간의 개선 추천 모델. 프로젝트 방침대로 후보 생성은 싼 모델, 성찰(무엇을 고칠지)은
# 강한 모델 - GEPA 성찰과 같은 모델을 쓴다. gpt-4o-mini 로는 실패를 고치는 제안이 한 번도
# 나오지 않았다 (CLAUDE.md 2026-10-02 작업 공간 2차).
SUGGEST_MODEL = os.environ.get("PPT_SUGGEST_MODEL") or service.REFLECTION_MODEL

# PPT_LIVE=1 이면 프론트가 보내는 demoMode 와 상관없이 실제 모델로 후보를
# 만든다. 프론트는 아직 demoMode: true 를 고정으로 보내므로, 백엔드만으로
# 실제 생성을 켜고 끌 수 있게 하려는 스위치다. 기본은 꺼짐.
LIVE = os.environ.get("PPT_LIVE") == "1"
FASTAPI_GEPA_LIVE = os.environ.get("PPT_FASTAPI_GEPA_LIVE", "1" if LIVE else "0") == "1"
SPRING_BOOT_GEPA_LIVE = os.environ.get("PPT_SPRING_BOOT_GEPA_LIVE", "1" if LIVE else "0") == "1"
WEB_GEPA_LIVE = os.environ.get("PPT_WEB_GEPA_LIVE", "1" if LIVE else "0") == "1"
PYTHON_WEB_GEPA_LIVE = os.environ.get("PPT_PYTHON_WEB_GEPA_LIVE", "1" if LIVE else "0") == "1"


def _live_key_available(model: str | None = None) -> bool:
    """OpenAI 모델의 키가 없으면 호출과 할당량 소비 전에 데모로 전환한다.

    다른 공급자의 키는 LiteLLM이 관리하므로 여기서 추측하지 않는다.
    """
    selected = model or DEFAULT_MODEL
    return not selected.startswith("openai/") or bool(os.environ.get("OPENAI_API_KEY"))
# 앱 DB 하나 (app_db.py, SQLite): 사용자 · 세션 · 저장한 작업 공간 프로젝트 · 하루
# 사용량 · 팀. 기본 위치 data/ 는 커밋되지 않는다.
DB = Database(os.environ.get("PPT_DB_PATH") or ROOT / "data" / "app.db")


def _quota(kind: str, total_env: str, total: int, user_env: str, per_user: int) -> Quota:
    """하루 상한 (quota.py). 서버 전체 상한 + 사람마다의 상한. 로그인하지 않은 방문자는
    모두 합쳐 한 사람 몫을 나눠 쓴다(PPT_ANON_<KIND>_PER_DAY 로 바꿀 수 있다).
    DB 에 남으므로 서버를 다시 켜도 초기화되지 않는다."""
    per = int(os.environ.get(user_env, str(per_user)))
    anon_env = user_env.replace("PPT_USER_", "PPT_ANON_")
    return Quota(lambda: DB, kind, total=int(os.environ.get(total_env, str(total))), per_user=per,
                 anon=int(os.environ.get(anon_env, str(per))))


# 실제 생성 세션 상한.
LIVE_SESSIONS = _quota("session", "PPT_LIVE_SESSIONS_PER_DAY", 60, "PPT_USER_SESSIONS_PER_DAY", 20)
# GEPA 최적화 상한. 한 번에 모델 호출이 수십 번이다.
MAX_OPTIMIZATIONS_PER_SESSION = 2
DAILY_OPTIMIZATIONS = _quota("optimize", "PPT_OPTIMIZATIONS_PER_DAY", 30, "PPT_USER_OPTIMIZATIONS_PER_DAY", 5)
OPTIMIZE_RUNS: dict[str, int] = {}
# 최적화 근거(전후 점수 등). 화면에서 "무슨 기준으로 다듬었는지" 보여 준다.
OPTIMIZE_REPORTS: dict[str, dict] = {}
# 팀 모드 (team.py). DB 에 남는다. 로그인한 사람은 자기 아이디로만 참여한다.
TEAMS = team.TeamStore(DB)
PERSONAL_PROMPTS = PersonalPromptStore(lambda: DB)
HANDOFFS = HandoffStore(lambda: DB)
CODING_OPTIMIZATIONS = CodingOptimizationJobs(lambda: DB)
CODING_GUIDES = CodingTeamGuides(lambda: DB)
CODING_TRIALS = CodingWorkTrials(lambda: DB)
DAILY_PREFERENCE_RUNS = _quota("preference", "PPT_PREFERENCE_RUNS_PER_DAY", 60, "PPT_USER_PREFERENCE_RUNS_PER_DAY", 20)
# 다른 출처에서 이 API 를 부르도록 허용할 주소 목록 (쉼표로 구분). 기본은
# 비어 있다 - React 화면은 Vite 프록시(/api)로 같은 출처에서 부르므로 CORS
# 헤더가 필요 없다. 예전처럼 "*" 를 주면 PPT_LIVE=1 로 켜 둔 동안 사용자가
# 연 아무 웹페이지나 서버 키로 다듬기·최적화를 호출할 수 있다.
ALLOWED_ORIGINS = frozenset(
    o.strip() for o in os.environ.get("PPT_CORS_ORIGINS", "").split(",") if o.strip()
)
# 비교 세션은 메모리에만 있다. 데모 세션은 하루 상한 없이 만들 수 있어서 지우지 않으면
# 방문할 때마다 쌓인다 (원문 12,000자에 코딩 후보 코드까지, 한 세션에 수십 KB). 새 세션을
# 만들 때 만든 지 SESSION_TTL_SECONDS 가 지난 세션과, MAX_SESSIONS 를 넘는 가장 오래된
# 세션을 지운다. 용량 정리에서는 최적화 중인 세션을 남기지만 TTL은 항상 적용한다.
MAX_SESSIONS = int(os.environ.get("PPT_MAX_SESSIONS", "500"))
SESSION_TTL_SECONDS = int(float(os.environ.get("PPT_SESSION_TTL_HOURS", "12")) * 3600)
SESSIONS: dict[str, service.SessionState] = {}
# 세션을 만든 시각(time.monotonic). 만든 순서대로 들어간다.
SESSION_STARTED: dict[str, float] = {}
SESSION_OWNERS: dict[str, str] = {}
COMPARISON_GUESTS: dict[str, float] = {}
COMPARISON_COOKIE = "ppt_comparison"
SESSIONS_LOCK = threading.Lock()


def _drop_session(session_id: str) -> None:
    """Call with SESSIONS_LOCK held; remove results and access metadata together."""
    for store in (SESSIONS, SESSION_STARTED, SESSION_OWNERS, OPTIMIZE_RUNS, OPTIMIZE_REPORTS):
        store.pop(session_id, None)


def _remember_session(state: service.SessionState, now: float | None = None, *, owner: str | None = None) -> None:
    """새 세션을 넣기 전에 오래된 세션을 지운다. SESSIONS_LOCK 을 잡은 채로 부른다."""
    now = time.monotonic() if now is None else now
    removable = [sid for sid in SESSION_STARTED
                 if getattr(SESSIONS.get(sid), "optimize_status", None) != "running"]
    stale = [sid for sid in SESSION_STARTED if now >= SESSION_STARTED[sid] + SESSION_TTL_SECONDS]
    overflow = len(SESSION_STARTED) - len(stale) - (MAX_SESSIONS - 1)
    if overflow > 0:
        stale_set = set(stale)
        stale += [sid for sid in removable if sid not in stale_set][:overflow]
    for sid in stale:
        _drop_session(sid)
    SESSIONS[state.session_id] = state
    SESSION_STARTED[state.session_id] = now
    if owner:
        SESSION_OWNERS[state.session_id] = owner


def _jsonable(value: Any) -> Any:
    """dataclass 내부의 PairView/Candidate를 JSON으로 바꾼다."""
    return asdict(value)


# 최종 프롬프트의 기본 언어. 도메인에 그 번역판이 없으면 원본("ko")을 쓴다.
DEFAULT_PROMPT_LANGUAGE = os.environ.get("PPT_PROMPT_LANGUAGE", "en")


def _prompt_languages(domain, template_id: str | None) -> list[str]:
    """화면이 고를 수 있는 언어, 기본값이 앞. 템플릿은 팀이 쓴 원문 하나뿐이다."""
    if template_id is not None:
        return ["ko"]
    languages = service.prompt_languages(domain)
    if DEFAULT_PROMPT_LANGUAGE in languages:
        languages = [DEFAULT_PROMPT_LANGUAGE] + [l for l in languages if l != DEFAULT_PROMPT_LANGUAGE]
    return languages


def _state_payload(state: service.SessionState) -> dict[str, Any]:
    payload = _jsonable(state)
    started = SESSION_STARTED.get(state.session_id)
    if started is not None:
        payload["expires_in_seconds"] = max(0, SESSION_TTL_SECONDS - (time.monotonic() - started))
    payload["round"] = state.round
    payload["answered"] = state.answered
    if state.domain_key == "coding" and state.demo_mode:
        from demos.coding_dataset import select_coding_task

        # 현재 A/B에 실제 사용한 합성 과제를 그대로 노출한다.
        payload["coding_demo_task"] = (
            select_coding_task(state.source_text, state.answered)["request"]
            if not state.done else None
        )
    if state.done:
        domain, estimator = service.current_estimate(state)
        languages = _prompt_languages(domain, state.template_id)
        prompts = {lang: service.final_prompt(domain, estimator, template_id=state.template_id, language=lang)
                   for lang in languages}
        default = languages[0]
        seed = prompts[default]
        payload["prompt_language"] = default
        # 선호를 정하지 못한 축 ("비슷해요"만 골랐다). 프롬프트에서 빠졌다는 것을 화면이 알린다.
        labels = domain.final_prompt.axis_labels if domain.final_prompt else {}
        payload["undecided_axes"] = [
            {"axis": name, "label": labels.get(name) or domain.axis(name).description}
            for name in service.undecided_axes(estimator)
        ]
        if state.prompt is None:
            payload["prompt"] = seed
            payload["prompts"] = prompts
            # 화면이 언어를 바꾸면 내보내기도 같이 바뀐다. 계산만 하고 모델은 안 부른다.
            payload["exports_by_language"] = {
                lang: [asdict(e) for e in service.exports_for(state, text, language=lang)]
                for lang, text in prompts.items()
            }
        else:
            # 최적화한 프롬프트는 기본 언어로 시작해 그 언어 하나뿐이다.
            payload["prompts"] = {default: state.prompt}
        # GEPA 는 후보가 시드보다 낫지 않으면 시드를 그대로 돌려준다. 그걸
        # "최적화가 적용됐다"고 표시하면 거짓이므로 바뀌었는지를 같이 준다.
        payload["optimize_changed"] = state.optimize_status == "done" and state.prompt != seed
        payload["optimize_report"] = OPTIMIZE_REPORTS.get(state.session_id)
        # 화면에 보이는 프롬프트를 도구별 형식으로. 계산만 하고 모델은 안 부른다.
        payload["exports"] = [asdict(e) for e in service.exports_for(
            state, payload.get("prompt") or state.prompt, language=default)]
    return payload


def _team_payload(code: str, user_id: int | None = None) -> dict[str, Any]:
    """팀 결과: 팀원 이름, 축마다 갈린 정도, 합친 선호로 조립한 팀 프롬프트와
    내보내기. 팀원별 원문이나 생성 결과는 담지 않는다."""
    domain_key, members = TEAMS.get(code)
    access = TEAMS.access(code, user_id)
    if access['protected'] and not access['is_member']:
        return {'code': code, 'name': '초대받은 팀', 'domain_key': domain_key, 'members': [], 'signedIn': [],
                'agreements': [], 'prompt': '', 'prompts': {}, 'exports': [], 'requires_join': True, **access}
    if domain_key == CODING_TEAM_DOMAIN:
        return CODING_GUIDES.get(code, user_id)
    domain = service.load_domain_for(_domain_path(domain_key))
    name = TEAMS.name_for(code)
    if not members:
        return {"code": code, "name": name, "domain_key": domain_key, "members": [], "signedIn": [], **access,
                "agreements": [], "prompt": "", "prompts": {}, "exports": [], "exports_by_language": {}}
    estimator, agreements = team.summarize(domain, members)
    rendered = _team_prompt_bundle(domain, estimator)
    # Instruction wording and the requested output language are independent.
    for other in _team_domains(domain_key):
        if other != domain_key:
            alternate = service.load_domain_for(_domain_path(other))
            alternate_estimator, _ = team.summarize(alternate, members)
            rendered["alternate_summary"] = _team_prompt_bundle(alternate, alternate_estimator)
    labels = domain.final_prompt.axis_labels if domain.final_prompt else {}
    return {
        **access,
        "code": code,
        "name": name,
        "domain_key": domain_key,
        "members": [m.name for m in members],
        # 로그인한 계정으로 참여한 사람 (화면이 이름 옆에 표시한다).
        "signedIn": [m.name for m in members if m.signed_in],
        "agreements": [
            {**asdict(a), "label": labels.get(a.axis) or domain.axis(a.axis).description}
            for a in agreements
        ],
        **rendered,
    }


def _team_prompt_bundle(domain, estimator):
    languages = _prompt_languages(domain, None)
    prompts = {lang: service.final_prompt(domain, estimator, team=True, language=lang) for lang in languages}
    exports = {
        lang: [asdict(e) for e in service.exports_for_estimate(
            domain, estimator, text, slug_suffix="-team", language=lang)]
        for lang, text in prompts.items()
    }
    default = languages[0]
    return {"prompt": prompts[default], "prompts": prompts, "prompt_language": default,
            "exports": exports[default], "exports_by_language": exports}


def _team_domains(key: str) -> tuple[str, ...]:
    # The two source languages share preference axes. Keep prompt rendering in the task language.
    summaries = ("summarization", "summarization_ko")
    return summaries if key in summaries else (key,)


def _domain_path(domain_key: str) -> str:
    allowed = {
        "coding": ROOT / "domains" / "coding" / "v2.yaml",
        "review": ROOT / "domains" / "review.yaml",
        "email": ROOT / "domains" / "email.yaml",
        "summarization": ROOT / "domains" / "summarization_grounded_v3.yaml",
        "summarization_ko": ROOT / "domains" / "summarization_ko_grounded_v3.yaml",
        "summarization_hybrid": ROOT / "domains" / "summarization_hybrid.yaml",
        "macsum_eval_agent": ROOT / "domains" / "macsum_eval_agent.yaml",
    }
    path = allowed.get(domain_key)
    if path is None:
        raise ValueError(f"지원하지 않는 도메인입니다: {domain_key}")
    return str(path)


# 프롬프트 자체는 비교 세션의 sourceText(과제 원문, 12,000자 한도)보다
# 훨씬 짧아야 정상이다. 큰 값을 받으면 사용자가 원문을 프롬프트 칸에
# 잘못 붙여넣은 것으로 보고 앞에서 거절한다.
MAX_POLISH_PROMPT_CHARS = 4_000
# 프롬프트 다듬기(가져온 프롬프트의 LLM 재작성, /api/polish) 하루 상한. 세션·최적화와 같은
# 방침이고, 재시작하면 0 으로 돌아가므로 결제 쪽 월 상한을 대신하지 않는다.
DAILY_POLISHES = _quota("polish", "PPT_POLISHES_PER_DAY", 60, "PPT_USER_POLISHES_PER_DAY", 20)


def _checklist_payload(items) -> list[dict[str, Any]]:
    return [{"name": r.name, "passed": r.passed, "note": r.note} for r in items]


def _polish_prompt_text(body: dict[str, Any]) -> str:
    prompt = str(body.get("prompt", "")).strip()
    if not prompt:
        raise ValueError("prompt가 필요합니다.")
    if len(prompt) > MAX_POLISH_PROMPT_CHARS:
        raise ValueError(f"prompt는 {MAX_POLISH_PROMPT_CHARS}자 이내여야 합니다.")
    return prompt


def _polish_checklist_only(body: dict[str, Any]) -> dict[str, Any]:
    """타이핑할 때마다 호출해도 되는 무료 경로 - 모델을 부르지 않는다."""
    prompt = _polish_prompt_text(body)
    return {"checklist": _checklist_payload(polish_checklist(prompt))}


def _polish_prompt(body: dict[str, Any]) -> dict[str, Any]:
    """제출 시 한 번만 부르는 경로 - 체크리스트 + LLM 재작성."""
    prompt = _polish_prompt_text(body)
    # 실제 모델 호출이므로 세션 생성과 같은 스위치를 따른다. 꺼져 있으면
    # 무료 점검표(/api/polish/checklist)만 쓸 수 있다.
    if not LIVE:
        raise ValueError("AI 다듬기는 실제 생성 모드에서만 쓸 수 있습니다 (서버를 PPT_LIVE=1 로 켜 주세요). "
                         "위의 구조 점검은 그대로 쓸 수 있습니다.")
    try:
        _take(DAILY_POLISHES, "AI 다듬기")
    except ValueError as exc:
        raise ValueError(f"{exc} 구조 점검은 계속 쓸 수 있습니다.") from None
    # 모델은 서버가 정한다. 요청 본문의 model 을 따르면 누구든 비싼 모델
    # 이름을 보내 서버 키로 호출할 수 있다.
    result = polish_prompt(prompt, model=DEFAULT_MODEL)
    return {
        "checklist": _checklist_payload(result.checklist),
        "suggestions": result.suggestions,
        "revisedPrompt": result.revised_prompt,
    }


# 개발자용 작업 공간 (prompt_workspace/). 서버는 프로젝트를 들고 있지 않는다 -
# 화면이 단계마다 프로젝트 JSON 을 보낸다. 모델을 부르는 것은 '설명 정리'와
# '시험 실행' 둘이고, 하루 상한을 같이 쓴다. 입력 오류로 멈춘 시험은 차감하지
# 않는다 (runner 의 before_call).
DAILY_WORKSPACE_CALLS = _quota("workspace", "PPT_WORKSPACE_CALLS_PER_DAY", 60, "PPT_USER_WORKSPACE_CALLS_PER_DAY", 30)
# 시험 기록은 최근 것만 오간다. 요청 본문 상한(256KB) 안에 머물게.
MAX_WORKSPACE_RUNS = 6

AUTH = AuthService(DB)
# 저장한 프로젝트는 로그인한 사용자 것만 보이고 열린다 (prompt_workspace/store.py).
WORKSPACE_STORE = ProjectStore(DB)
# 가입을 막고 기존 계정만 쓰게 하려면 0. 기본은 열림 (로컬 도구).
ALLOW_SIGNUP = os.environ.get("PPT_ALLOW_SIGNUP", "1") != "0"
# HTTPS 로 배포할 때 1. 로컬 http 에서 켜면 브라우저가 쿠키를 보내지 않는다.
COOKIE_SECURE = os.environ.get("PPT_COOKIE_SECURE") == "1"
SESSION_COOKIE = "ppt_session"


_REQUEST = threading.local()


def _subject() -> str:
    handler = getattr(_REQUEST, "handler", None)
    user = handler._current_user() if handler is not None else None
    return subject_for(user.id if user else None)


def _take(quota, what: str) -> None:
    """한 번 차감한다. 막히면 이유에 맞는 문구로 ValueError (400)."""
    subject = _subject()
    blocked = quota.try_consume(subject)
    if blocked is None:
        return
    if blocked == "total":
        raise ValueError(f"오늘 이 서버에 배정된 {what} 횟수를 모두 썼습니다. 내일 다시 시도해 주세요.")
    if subject == "anon":
        raise ValueError(f"로그인하지 않은 방문자에게 배정된 오늘의 {what} 횟수를 모두 썼습니다. "
                         "로그인하면 개인 몫이 따로 생깁니다.")
    raise ValueError(f"오늘 내 {what} 횟수를 모두 썼습니다. 내일 다시 시도해 주세요.")


def quota_left() -> dict[str, int]:
    """지금 요청한 사람의 오늘 남은 횟수 (/api/auth/me 가 보여 준다)."""
    subject = _subject()
    quotas = {"session": LIVE_SESSIONS, "optimize": DAILY_OPTIMIZATIONS,
              "polish": DAILY_POLISHES, "workspace": DAILY_WORKSPACE_CALLS, "preference": DAILY_PREFERENCE_RUNS}
    return {kind: q.left(subject) for kind, q in quotas.items() if hasattr(q, "left")}


def _consume_workspace_call() -> None:
    if not LIVE:
        raise ValueError("AI 호출은 실제 생성 모드에서만 쓸 수 있습니다 (서버를 PPT_LIVE=1 로 켜 주세요).")
    _take(DAILY_WORKSPACE_CALLS, "작업 공간 AI 호출")


def _ws_project(body: dict[str, Any]) -> dict[str, Any]:
    project = validate_project(body.get("project"))
    project["runs"] = project["runs"][-MAX_WORKSPACE_RUNS:]
    return project


def _ws_payload(project: dict[str, Any]) -> dict[str, Any]:
    return {"project": project, "status": ws_status(project)}


def _workspace_sample() -> dict[str, Any]:
    """AI 호출 없이 미리 정리해 둔 샘플. 실제 구조화 결과가 아니다."""
    project = new_project(ws_sample.TITLE, ws_sample.SAMPLE_DESCRIPTION)
    project["requirements"] = ws_sample.sample_requirements()
    project["check_set"] = ws_sample.NAME
    return {**_ws_payload(project), "input": ws_sample.SAMPLE_INPUT, "live": LIVE,
            "notes": ["샘플 요구사항은 미리 정리해 둔 것입니다 (AI 호출 없음). 실제 계정 데이터가 아닙니다."]}


def _workspace_structure(body: dict[str, Any]) -> dict[str, Any]:
    raw = str(body.get("description", ""))
    example = str(body.get("exampleOutput", ""))
    if not raw.strip():
        raise ValueError("업무 설명을 적어 주세요.")
    _consume_workspace_call()
    result = ws_requirements.structure(raw, example, model=DEFAULT_MODEL)
    project = new_project(str(body.get("title", ""))[:100], raw, example)
    project["requirements"] = result["requirements"]
    return {**_ws_payload(project), "notes": result["notes"], "cached": result["cached"]}


def _workspace_run(body: dict[str, Any]) -> dict[str, Any]:
    project = _ws_project(body)
    record = ws_runner.run(project, body.get("input"), model=DEFAULT_MODEL, live=LIVE,
                           before_call=_consume_workspace_call)
    return {"run": record}


def _workspace_export(body: dict[str, Any]) -> dict[str, Any]:
    project = _ws_project(body)
    data = ws_exports.build_zip(project, body.get("input"), include_data=bool(body.get("includeData", False)))
    return {"filename": "prompt-package.zip", "zipBase64": base64.b64encode(data).decode("ascii")}


def _workspace_resolve(body: dict[str, Any]) -> dict[str, Any]:
    project = ws_questions.resolve(
        _ws_project(body), str(body.get("questionId", "")), str(body.get("answer", "")), str(body.get("target", "")),
    )
    return _ws_payload(project)


def _workspace_store_get(user: User, parts: list[str]) -> dict[str, Any]:
    """GET /api/workspace/projects[/<id>[/versions/<n>]]"""
    if len(parts) == 4:
        return {"projects": WORKSPACE_STORE.list(user.id)}
    if len(parts) == 5:
        return WORKSPACE_STORE.open(user.id, parts[4])
    if len(parts) == 7 and parts[5] == "versions" and parts[6].isdigit():
        return {"project": WORKSPACE_STORE.version(user.id, parts[4], int(parts[6]))}
    raise LookupError("찾을 수 없는 경로입니다.")


def _workspace_store_post(user: User, parts: list[str], body: dict[str, Any]) -> dict[str, Any]:
    """POST /api/workspace/projects (저장) · /<id>/restore · /<id>/delete
    · /<id>/share · /<id>/unshare · /<id>/draft · /<id>/discard-draft"""
    if len(parts) == 4:
        return WORKSPACE_STORE.save(user.id, _ws_project(body), str(body.get("label", "")))
    if len(parts) == 6 and parts[5] == "share":
        return {"members": WORKSPACE_STORE.share(user.id, parts[4], str(body.get("username", "")),
                                                 str(body.get("role", "")))}
    if len(parts) == 6 and parts[5] == "unshare":
        return {"members": WORKSPACE_STORE.unshare(user.id, parts[4], str(body.get("username", "")))}
    if len(parts) == 6 and parts[5] == "draft":
        project = _ws_project(body)
        if project["id"] != parts[4]:
            raise ValueError("자동 저장할 프로젝트 id 가 경로와 다릅니다.")
        return WORKSPACE_STORE.save_draft(user.id, project)
    if len(parts) == 6 and parts[5] == "discard-draft":
        WORKSPACE_STORE.discard_draft(user.id, parts[4])
        return {"discarded": parts[4]}
    if len(parts) == 6 and parts[5] == "restore":
        try:
            version = int(body.get("version"))
        except (TypeError, ValueError):
            raise ValueError("복원할 버전 번호가 필요합니다.")
        return WORKSPACE_STORE.restore(user.id, parts[4], version)
    if len(parts) == 6 and parts[5] == "delete":
        WORKSPACE_STORE.delete(user.id, parts[4])
        return {"deleted": parts[4]}
    raise LookupError("찾을 수 없는 경로입니다.")


def _user_payload(user: User | None) -> dict[str, Any] | None:
    return None if user is None else {"id": user.id, "username": user.username}


def _session_cookie(token: str) -> str:
    cookie = (f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; "
              f"Max-Age={14 * 24 * 3600}")
    return cookie + ("; Secure" if COOKIE_SECURE else "")


def _clear_cookie() -> str:
    return f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0" + ("; Secure" if COOKIE_SECURE else "")


def _workspace_suggest(body: dict[str, Any]) -> dict[str, Any]:
    """개선 방향 추천. 코드 제안은 언제나, AI 제안은 실제 생성 모드에서만 (하루 상한 차감)."""
    project = _ws_project(body)
    if project.get("artifact") is None or ws_status(project)["stage"] != "built":
        raise ValueError("지금 요구사항으로 만든 프롬프트가 있어야 개선 방향을 추천할 수 있습니다.")
    if LIVE:
        _consume_workspace_call()
    return ws_suggest.suggest(project, model=SUGGEST_MODEL, use_ai=LIVE)


def _workspace_trial_suggestions(body: dict[str, Any]) -> dict[str, Any]:
    """제안마다 같은 입력으로 시험해 검사 변화를 센다. 지금 지침 1회 + 제안 수만큼 모델을
    부르므로(캐시된 것도 상한에서는 센다) 남은 횟수가 모자라면 시작하기 전에 거절한다."""
    if not LIVE:
        raise ValueError("제안 시험은 실제 생성 모드에서만 쓸 수 있습니다 (서버를 PPT_LIVE=1 로 켜 주세요).")
    project = _ws_project(body)
    picked = ws_suggest.parse_picked(body.get("suggestions"))
    # 화면이 보낸 표시가 아니라 서버가 다시 잰 수로 필요한 호출을 센다.
    needed = 1 + ws_suggest.testable_count(project, picked)
    left = DAILY_WORKSPACE_CALLS.left(_subject())
    if left < needed:
        raise ValueError(f"제안 시험에 AI 호출 {needed}회가 필요한데 오늘 남은 횟수는 {left}회입니다.")
    values = body.get("input")
    return ws_suggest.trial(
        project, picked,
        lambda p: ws_runner.run(p, values, model=DEFAULT_MODEL, live=LIVE, before_call=_consume_workspace_call),
    )


def _workspace_apply_suggestions(body: dict[str, Any]) -> dict[str, Any]:
    """고른 제안을 적용한 지침 후보. 모델을 부르지 않고 프로젝트도 바꾸지 않는다."""
    picked = ws_suggest.parse_picked(body.get("suggestions"))
    return ws_suggest.apply(_ws_project(body), picked, allow_rule_changes=bool(body.get("allowRuleChanges")))


WORKSPACE_ROUTES = {
    "/api/workspace/suggest": _workspace_suggest,
    "/api/workspace/apply-suggestions": _workspace_apply_suggestions,
    "/api/workspace/trial-suggestions": _workspace_trial_suggestions,
    "/api/workspace/resolve": _workspace_resolve,
    "/api/workspace/status": lambda body: _ws_payload(_ws_project(body)),
    "/api/workspace/structure": _workspace_structure,
    "/api/workspace/confirm": lambda body: _ws_payload(ws_builder.confirm(_ws_project(body))),
    "/api/workspace/build": lambda body: _ws_payload(ws_builder.build(_ws_project(body))),
    "/api/workspace/run": _workspace_run,
    "/api/workspace/export": _workspace_export,
}


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "PreferencePromptAPI/1.0"

    def _send(self, status: int, body: dict[str, Any], cookies: list[str] | None = None) -> None:
        encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        # 로그인 응답이 캐시에 남지 않게.
        self.send_header("Cache-Control", "no-store")
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        origin = self.headers.get("Origin")
        if origin and origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(encoded)

    def _read_json(self, limit: int = 256_000) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        # 음수면 rfile.read(-1) 이 연결이 끊길 때까지 기다린다.
        if length < 0:
            raise ValueError("Content-Length가 올바르지 않습니다.")
        if length > limit:
            # A modest over-limit body may already be in flight. On Windows,
            # closing with unread bytes can reset the connection before the JSON
            # error arrives. Drain a bounded amount without parsing or retaining it.
            if length <= max(limit * 2, 1_048_576):
                previous_timeout = self.connection.gettimeout()
                deadline = time.monotonic() + 1
                remaining = length
                try:
                    while remaining and time.monotonic() < deadline:
                        self.connection.settimeout(max(.001, deadline - time.monotonic()))
                        chunk = self.rfile.read(min(remaining, 65536))
                        if not chunk:
                            break
                        remaining -= len(chunk)
                except OSError:
                    pass
                finally:
                    self.connection.settimeout(previous_timeout)
            raise ValueError("요청 본문이 너무 큽니다.")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("JSON 객체가 필요합니다.")
        return data

    # --- 로그인 -----------------------------------------------------------------

    def _session_token(self) -> str | None:
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        morsel = jar.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def _current_user(self) -> User | None:
        if not hasattr(self, "_user_cache"):
            self._user_cache = AUTH.user_for(self._session_token())
        return self._user_cache

    def _comparison_guest(self) -> str | None:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COMPARISON_COOKIE)
        except CookieError:
            return None
        return hashlib.sha256(cookie.value.encode()).hexdigest() if cookie else None

    def _comparison_owner(self) -> str | None:
        # Revalidate after slow generation too: a cached user may have logged out.
        token = self._session_token()
        if token:
            user = AUTH.user_for(token)
            return f"user:{user.id}:{hashlib.sha256(token.encode()).hexdigest()}" if user else None
        guest = self._comparison_guest()
        issued = COMPARISON_GUESTS.get(guest)
        if issued is not None and time.monotonic() < issued + SESSION_TTL_SECONDS:
            return f"guest:{guest}"
        return None

    def _comparison_start_owner(self) -> tuple[str, list[str]]:
        """Called under SESSIONS_LOCK. Guests receive a server-created HttpOnly secret."""
        owner = self._comparison_owner()
        if self._session_token():
            if owner is None:
                raise AuthError("로그인이 만료되었습니다. 다시 로그인해 주세요.")
            return owner, []
        now = time.monotonic()
        for digest, issued in list(COMPARISON_GUESTS.items()):
            if now >= issued + SESSION_TTL_SECONDS:
                COMPARISON_GUESTS.pop(digest, None)
        if owner:
            token = SimpleCookie(self.headers.get("Cookie", ""))[COMPARISON_COOKIE].value
            digest = owner.removeprefix("guest:")
        else:
            token = secrets.token_urlsafe(32)
            digest = hashlib.sha256(token.encode()).hexdigest()
            while len(COMPARISON_GUESTS) >= max(1, MAX_SESSIONS):
                COMPARISON_GUESTS.pop(next(iter(COMPARISON_GUESTS)))
            self._new_comparison_owner = f"guest:{digest}"
        COMPARISON_GUESTS[digest] = now
        cookie = (f"{COMPARISON_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; "
                  f"Max-Age={SESSION_TTL_SECONDS}" + ("; Secure" if COOKIE_SECURE else ""))
        return f"guest:{digest}", [cookie]

    def _comparison_state(self, session_id: str) -> service.SessionState | None:
        """Called under SESSIONS_LOCK. Unknown/foreign/expired sessions look identical."""
        started = SESSION_STARTED.get(session_id)
        if started is None:
            return None
        if started is not None and time.monotonic() >= started + SESSION_TTL_SECONDS:
            _drop_session(session_id)
        owner = self._comparison_owner()
        if not owner or SESSION_OWNERS.get(session_id) != owner:
            return None
        return SESSIONS.get(session_id)

    def _comparison_missing(self) -> None:
        self._send(404, {"error": "비교 세션이 만료되었거나 접근할 수 없습니다. 다시 시작해 주세요.",
                         "code": "comparison_unavailable"})

    def _comparison_save(self, original: service.SessionState, updated: service.SessionState) -> bool:
        with SESSIONS_LOCK:
            current = self._comparison_state(original.session_id)
            if current is None:
                self._comparison_missing()
                return False
            if current is not original or current.optimize_status == "running":
                raise service.StaleChoiceError("비교 상태가 변경되었습니다. 현재 화면을 다시 확인해 주세요.")
            SESSIONS[original.session_id] = updated
        return True

    def _comparison_auth_transition(self, token: str | None = None, user: User | None = None) -> str:
        """Login promotes this guest's sessions; account changes/logout revoke old access."""
        with SESSIONS_LOCK:
            old = self._comparison_owner()
            auth_token = self._session_token()
            auth_suffix = f":{hashlib.sha256(auth_token.encode()).hexdigest()}" if auth_token else None
            guest = self._comparison_guest()
            guest_owner = f"guest:{guest}" if guest else None
            new = f"user:{user.id}:{hashlib.sha256(token.encode()).hexdigest()}" if token and user else None
            for sid, owner in list(SESSION_OWNERS.items()):
                if new and old == guest_owner and owner == old:
                    SESSION_OWNERS[sid] = new
                elif owner and (owner in (old, guest_owner) or (auth_suffix and owner.endswith(auth_suffix))):
                    _drop_session(sid)
            if guest:
                COMPARISON_GUESTS.pop(guest, None)
        return (f"{COMPARISON_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
                + ("; Secure" if COOKIE_SECURE else ""))

    def _client_address(self) -> str:
        """로그인 실패를 셀 방문자 주소.

        Vite 프록시를 거치면 서버가 보는 주소는 모두 127.0.0.1 이라, 그대로 세면 한 사람의
        실패가 모든 사람의 로그인을 막는다. 직접 연결한 쪽이 이 컴퓨터(루프백)일 때만
        프록시가 붙인 X-Forwarded-For 를 믿고, 그중 **마지막** 주소를 쓴다 - 프록시가 직접
        본 주소이고, 앞부분은 방문자가 헤더에 마음대로 적을 수 있다. 서버를 외부에 열면
        (PPT_API_HOST) 바깥 연결은 루프백이 아니므로 헤더를 무시한다."""
        direct = self.client_address[0]
        if direct in ("127.0.0.1", "::1"):
            forwarded = [a.strip() for a in self.headers.get("X-Forwarded-For", "").split(",") if a.strip()]
            if forwarded:
                return forwarded[-1]
        return direct

    def _cross_site(self) -> bool:
        """다른 사이트에서 온 POST 인가. 쿠키로 로그인한 상태를 다른 사이트가
        이용하지 못하게(CSRF) 막는다. SameSite=Lax 쿠키와 JSON 전용 본문이 1차 방어이고,
        이것은 2차다. Origin 이 없으면(curl·테스트·같은 출처의 일부 요청) 통과시킨다."""
        origin = self.headers.get("Origin")
        if not origin or origin in ALLOWED_ORIGINS:
            return False
        # 앞단 프록시(Vite 개발 서버 등)가 Host 를 바꿨으면 원래 Host 를 X-Forwarded-Host 로
        # 알려 준다. 이 서버는 127.0.0.1 에서만 열리므로 그 헤더를 보낼 수 있는 것은 같은
        # 컴퓨터의 프록시뿐이다 - 외부에 열 때는 이 가정을 다시 봐야 한다.
        hosts = {self.headers.get("Host", "")}
        hosts.update(h.strip() for h in self.headers.get("X-Forwarded-Host", "").split(",") if h.strip())
        return urlparse(origin).netloc not in hosts

    def _auth_route(self, path: str, body: dict[str, Any]) -> None:
        if path == "/api/auth/signup":
            if not ALLOW_SIGNUP:
                self._send(403, {"error": "이 서버는 새 가입을 받지 않습니다."})
                return
            try:
                user, token = AUTH.signup(str(body.get("username", "")), str(body.get("password", "")),
                                          address=self._client_address())
            except TooManyAttempts as exc:
                self._send(429, {"error": str(exc)})
                return
            print(f"[auth] 가입 {user.username}", flush=True)
            cleared = self._comparison_auth_transition(token, user)
            self._send(200, {"user": _user_payload(user)}, cookies=[_session_cookie(token), cleared])
            return
        if path == "/api/auth/login":
            try:
                user, token = AUTH.login(str(body.get("username", "")), str(body.get("password", "")),
                                         address=self._client_address())
            except TooManyAttempts as exc:
                self._send(429, {"error": str(exc)})
                return
            cleared = self._comparison_auth_transition(token, user)
            self._send(200, {"user": _user_payload(user)}, cookies=[_session_cookie(token), cleared])
            return
        if path == "/api/auth/logout":
            cleared = self._comparison_auth_transition()
            AUTH.logout(self._session_token())
            self._send(200, {"user": None}, cookies=[_clear_cookie(), cleared])
            return
        if path in ("/api/auth/password", "/api/auth/delete"):
            user = self._current_user()
            if user is None:
                self._send(401, {"error": "로그인이 필요합니다."})
                return
            try:
                if path == "/api/auth/password":
                    token = AUTH.change_password(user, str(body.get("current", "")), str(body.get("new", "")),
                                                 address=self._client_address())
                    cleared = self._comparison_auth_transition()
                    self._send(200, {"user": _user_payload(user)}, cookies=[_session_cookie(token), cleared])
                else:
                    AUTH.delete_account(user, str(body.get("password", "")), address=self._client_address())
                    print(f"[auth] 탈퇴 {user.username}", flush=True)
                    cleared = self._comparison_auth_transition()
                    self._send(200, {"user": None}, cookies=[_clear_cookie(), cleared])
            except TooManyAttempts as exc:
                self._send(429, {"error": str(exc)})
            return
        self._send(404, {"error": "찾을 수 없는 경로입니다."})

    def do_OPTIONS(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._send(204, {})

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        _REQUEST.handler = self
        path = urlparse(self.path).path.rstrip("/")
        if path == "/api/health":
            # live: 화면이 열리자마자 세션을 만들지 말지 정하는 데 쓴다. 실제
            # 생성 모드에서 자동으로 세션을 열면 방문만으로 하루 상한이 준다.
            self._send(200, {"ok": True, "demoAvailable": True, "live": LIVE,
                             "liveConfigured": LIVE and _live_key_available()})
            return
        if path == "/api/auth/me":
            user = self._current_user()
            self._send(200, {
                "user": _user_payload(user),
                "signupOpen": ALLOW_SIGNUP,
                # 탈퇴하면 공유받은 사람에게서도 사라질 내 프로젝트 수 (화면이 미리 알린다).
                "ownedShared": AUTH.owned_shared_count(user) if user else 0,
                # 오늘 남은 AI 횟수 (로그인 안 했으면 익명 공용 몫).
                "quota": quota_left(),
            })
            return
        if path.startswith("/api/coding-work/"):
            self._coding_workflow(path)
            return
        if path == "/api/teams":
            # 계정 팀 결과는 참여자만 본다. 익명 팀은 공개 체험용이다.
            user = self._current_user()
            if user is None:
                self._send(401, {"error": "로그인하면 내가 참여한 팀을 모아 볼 수 있습니다. 계정 팀의 결과는 참여자에게만 공개됩니다."})
                return
            self._send(200, {"teams": [asdict(t) for t in TEAMS.list_for_user(user.id)
                                       if t.domain_key != "idle_tracker"]})
            return
        if self._minutes_route(path) or self._space_route(path):
            return
        if len(parts := path.split("/")) == 4 and parts[:3] == ["", "api", "teams"]:
            try:
                user = self._current_user()
                self._send(200, {"team": _team_payload(parts[3], user.id if user else None)})
            except (team.TeamError, ValueError) as exc:
                self._send(404, {"error": str(exc)})
            return
        if path == "/api/workspace/sample":
            self._send(200, _workspace_sample())
            return
        if path.startswith("/api/workspace/projects"):
            self._workspace_store(lambda user, parts: _workspace_store_get(user, parts), path)
            return
        if path == "/api/templates":
            self._send(200, {"templates": [asdict(t) for t in template_library.library()]})
            return
        if path == "/api/preferences" or path.startswith("/api/preferences/"):
            self._personal_prompts(path)
            return
        if path == "/api/handoffs" or path.startswith("/api/handoffs/"):
            self._handoffs(path)
            return
        if path.startswith("/api/coding-instructions/optimizations"):
            self._coding_optimizations(path)
            return
        # 최적화 진행률을 폴링하는 경로. /api/sessions/<id>
        parts = path.split("/")
        if len(parts) == 4 and parts[:3] == ["", "api", "sessions"]:
            with SESSIONS_LOCK:
                state = self._comparison_state(parts[3])
            if state is None:
                self._comparison_missing()
                return
            self._send(200, {"session": _state_payload(state)})
            return
        self._send(404, {"error": "찾을 수 없는 경로입니다."})

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        _REQUEST.handler = self
        path = urlparse(self.path).path.rstrip("/")
        if self._cross_site():
            self._send(403, {"error": "다른 사이트에서 보낸 요청은 받지 않습니다."})
            return
        try:
            parts = path.split("/")
            uploading = len(parts) == 5 and parts[:3] == ["", "api", "handoffs"] and parts[4] == "attach"
            if uploading and self._current_user() is None:
                self._send(401, {"error": "파일을 첨부하려면 로그인해 주세요."})
                return
            body = self._read_json(MAX_UPLOAD_JSON if uploading else 256_000)
            if path == "/api/summary-contract":
                from summary_contracts_v2 import prepare_summary_contract

                self._send(200, prepare_summary_contract(body))
                return
            if self._minutes_route(path, body) or self._space_route(path, body):
                return
            if path.startswith("/api/auth/"):
                self._auth_route(path, body)
                return
            if path.startswith("/api/coding-work/"):
                self._coding_workflow(path, body)
                return
            if path == "/api/preferences" or path.startswith("/api/preferences/"):
                self._personal_prompts(path, body)
                return
            if path == "/api/handoffs" or path.startswith("/api/handoffs/"):
                self._handoffs(path, body)
                return
            if path == "/api/coding-instructions/preview":
                self._send(200, {"draft": build_coding_instructions(body.get("profile"))})
                return
            if path == "/api/coding-instructions/review":
                profile = build_coding_instructions(body.get("profile"))["profile"]
                self._send(200, {"inspection": inspect_answer(profile, body.get("answer"), body.get("isPatch"))})
                return
            if path == "/api/coding-instructions/examples":
                profile = build_coding_instructions(body.get("profile"))["profile"]
                self._send(200, {"examples": (build_adaptive_coding_elicitation(profile) if body.get('protocol') == 'adaptive-v1' else
                                            build_coding_elicitation(profile) if body.get('protocol') == 'repeated-v1'
                                             else build_coding_examples(profile))})
                return
            if path.startswith("/api/coding-instructions/optimizations"):
                self._coding_optimizations(path, body)
                return
            if path == "/api/sessions":
                self._start_session(body)
                return
            if path == "/api/teams":
                user = self._current_user()
                if user is None:
                    self._send(401, {"error": "로그인한 계정으로만 새 팀을 만들 수 있습니다."})
                    return
                domain_key = str(body.get("domainKey", "coding"))
                _domain_path(domain_key)
                code = TEAMS.create(str(body.get("name", "")), domain_key, user.id)
                self._send(201, {"team": _team_payload(code, user.id)})
                return
            if path.startswith('/api/teams/') and path.endswith('/invitation'):
                user = self._current_user()
                if user is None:
                    self._send(401, {'error': '팀을 만든 계정으로 로그인해 주세요.'})
                    return
                if type(body.get('enabled')) is not bool:
                    raise ValueError('초대 상태를 확인해 주세요.')
                code = path.split('/')[3]
                TEAMS.set_invitation(code, user.id, body['enabled'])
                self._send(200, {'team': _team_payload(code, user.id)})
                return
            if path == "/api/polish/checklist":
                self._send(200, _polish_checklist_only(body))
                return
            if path == "/api/polish":
                self._send(200, _polish_prompt(body))
                return
            if path in WORKSPACE_ROUTES:
                self._send(200, WORKSPACE_ROUTES[path](body))
                return
            if path.startswith("/api/workspace/projects"):
                self._workspace_store(lambda user, parts: _workspace_store_post(user, parts, body), path)
                return
            if path.startswith("/api/teams/") and path.endswith("/members"):
                self._join_team(path.split("/")[3], body)
                return
            if path.startswith("/api/sessions/") and path.endswith("/optimize"):
                self._start_optimize(path.split("/")[3])
                return
            if path.startswith("/api/sessions/") and path.endswith("/undo"):
                self._undo_choice(path.split("/")[3])
                return
            if path.startswith("/api/sessions/") and path.endswith("/choices"):
                session_id = path.split("/")[3]
                self._submit_choice(session_id, body)
                return
            self._send(404, {"error": "찾을 수 없는 경로입니다."})
        except service.StaleChoiceError as exc:
            self._send(409, {"error": str(exc)})
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - API 응답으로 안전하게 변환
            # 공급자 오류 원문에는 키 일부가 들어 있을 수 있어 유형만 기록한다.
            print(f"[error] {type(exc).__name__} (요청 본문·예외 원문 생략)", flush=True)
            self._send(500, {"error": service.describe_api_error(exc)})

    def _space_route(self, path, body=None):
        parts = path.strip("/").split("/")
        if parts[:2] != ["api", "my-space"]:
            return False
        user = self._current_user()
        if not user:
            self._send(401, {"error": "로그인한 뒤 내 공간을 열어 주세요."})
            return True
        try:
            if body is not None and parts[2:] in (["ai-quote"], ["ai-summary"]):
                result = meeting_ai.handle(DB, user.id, body, parts[-1] == "ai-summary",
                                           lambda: _take(DAILY_WORKSPACE_CALLS, "회의록 AI 요약"))
            else:
                result = personal_space.handle(DB, user.id, parts[2:], body)
            self._send(200, result)
        except (personal_space.PageConflict, team_minutes.MinutesConflict) as exc:
            self._send(409, {"error": str(exc)})
        except PermissionError as exc:
            self._send(403, {"error": str(exc)})
        except LookupError as exc:
            self._send(404, {"error": str(exc)})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})
        return True

    def _minutes_route(self, path, body=None):
        parts = path.strip("/").split("/")
        if parts[:2] != ["api", "teams"] or parts[3:4] != ["minutes"]:
            return False
        user = self._current_user()
        if not user:
            self._send(401, {"error": "팀 회의록은 로그인 후 이용해 주세요."})
            return True
        try:
            result = team_minutes.handle(DB, parts[2], user.id, parts[4:], body)
            self._send(200, result)
        except PermissionError as exc:
            self._send(403, {"error": str(exc)})
        except LookupError as exc:
            self._send(404, {"error": str(exc)})
        except team_minutes.MinutesConflict as exc:
            self._send(409, {"error": str(exc)})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})
        return True

    def _handoffs(self, path: str, body: dict | None = None) -> None:
        user = self._current_user()
        if user is None:
            self._send(401, {"error": "로그인하면 내 작업과 나에게 공유된 인수인계를 볼 수 있습니다."})
            return
        parts = path.split("/")
        try:
            if len(parts) == 3:
                if body is None:
                    self._send(200, {"handoffs": HANDOFFS.list_for(user.id)})
                else:
                    self._send(201, {"handoff": HANDOFFS.create(user.id, body)})
                return
            if len(parts) == 4 and body is None:
                self._send(200, {"handoff": HANDOFFS.get(user.id, parts[3])})
                return
            if len(parts) == 6 and parts[4] == "files" and body is None:
                query = parse_qs(urlparse(self.path).query)
                file = HANDOFFS.file(user.id, parts[3], parts[5], int(query.get("revision", ["0"])[0]))
                inline = query.get("view") == ["1"] and file["content_type"] != "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", file["content_type"] if inline else "application/octet-stream")
                disposition = "inline" if inline else "attachment"
                self.send_header("Content-Disposition", f"{disposition}; filename=\"attachment\"; filename*=UTF-8''{quote(file['name'], safe='')}")
                self.send_header("Content-Length", str(file["size"]))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; base-uri 'none'; form-action 'none'")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                self.wfile.write(file["data"])
                return
            if len(parts) in (5, 6) and parts[4] == "history" and body is None:
                if len(parts) == 5:
                    self._send(200, {"history": HANDOFFS.history(user.id, parts[3])})
                else:
                    self._send(200, {"snapshot": HANDOFFS.history(user.id, parts[3], int(parts[5]))})
                return
            if len(parts) == 5 and body is not None and parts[4] in ("update", "share", "claim", "complete", "reopen", "attach", "detach"):
                self._send(200, {"handoff": HANDOFFS.change(user.id, parts[3], parts[4], body)})
                return
            self._send(404, {"error": "찾을 수 없는 경로입니다."})
        except HandoffConflict as exc:
            self._send(409, {"error": str(exc)})
        except LookupError as exc:
            self._send(404, {"error": str(exc)})
        except PermissionError as exc:
            self._send(403, {"error": str(exc)})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})

    def _coding_optimizations(self, path: str, body: dict | None = None) -> None:
        parts = path.split('/')
        model_ready = _live_key_available(CODING_MODEL) and _live_key_available(service.REFLECTION_MODEL)
        environments = {key: {'enabled': flag and model_ready, 'reason': '' if flag and model_ready else
            f'현재 서버는 {label} GEPA 실제 AI 호출이 꺼져 있거나 모델 설정이 준비되지 않았어요.'}
            for key, flag, label in [('fastapi', FASTAPI_GEPA_LIVE, 'FastAPI'), ('spring_boot', SPRING_BOOT_GEPA_LIVE, 'Spring Boot')]}
        tooling = web_gepa_available()
        for key, (language, framework, mode) in ENVIRONMENTS.items():
            if mode in ('flask','django'):
                enabled = PYTHON_WEB_GEPA_LIVE and model_ready
                environments[key] = {'enabled':enabled,
                    'evaluation_scope': ('Flask GET 경로·request.args·정수 입력·JSON 400 응답·반환 계산식을 코드 구조에서 확인합니다.' if mode == 'flask' else
                        'Django URL 설정·GET 전용 함수형 뷰·정수 입력·JsonResponse의 400 응답·반환 계산식을 코드 구조에서 확인합니다.')
                        + ' 실제 서버·DB·설정·보안 검사는 하지 않습니다.',
                    'reason': '' if enabled else f'현재 서버는 {framework} GEPA 실제 호출이 꺼져 있거나 모델 설정이 준비되지 않았어요.'}
            if mode in ('react', 'express', 'vue', 'nextjs', 'nestjs'):
                environments[key] = {'enabled': WEB_GEPA_LIVE and model_ready and tooling,
                    'evaluation_scope': ('NestJS의 컨트롤러·GET/Query·모듈 등록·서비스 주입·BadRequestException과 계산값을 제한된 코드 구조에서 확인합니다. 실제 Nest 빌드·DI 컨테이너·HTTP·파이프·DB·보안 검사는 하지 않습니다.' if mode == 'nestjs' else
                        'Next.js App Router의 route.ts/js 파일 위치·export GET·쿼리 입력·JSON 400 응답·반환 계산식을 제한된 코드 구조에서 확인합니다. 실제 Next.js 빌드·서버·화면·캐싱·타입·보안 검사는 하지 않습니다.' if mode == 'nextjs' else
                        'Vue 3 script setup·숫자 props·v-if 오류 표시·계산값을 제한된 코드·템플릿 구조에서 확인합니다. 실제 Vue 컴파일·브라우저 렌더링·반응성·타입 검사는 하지 않습니다.' if mode == 'vue' else
                        'React props·오류 표시·계산값을 코드 구조에서 확인합니다. 실제 브라우저 화면·타입 검사는 하지 않습니다.' if mode == 'react' else
                        'Express GET 경로·쿼리 입력·400 오류 응답·반환 계산식을 코드 구조에서 확인합니다. 실제 서버를 실행하지 않습니다.'),
                    'reason': '' if WEB_GEPA_LIVE and model_ready and tooling else
                    ('이 환경의 정적 검사에는 Node.js와 기존 프론트 의존성(npm ci --prefix frontend)이 필요해요.' if not tooling else
                     f'현재 서버는 {language}/{framework} GEPA 실제 호출이 꺼져 있거나 모델 설정이 준비되지 않았어요.')}
        try:
            if parts[:4] != ['', 'api', 'coding-instructions', 'optimizations']:
                raise LookupError('찾을 수 없는 개선 경로입니다.')
            if len(parts) == 4 and body is None:
                self._send(200, {**environments['fastapi'], 'environments': environments, 'call_limit': FASTAPI_GEPA_CALL_LIMIT,
                    'retention_seconds': 7 * 86400})
                return
            user = self._current_user()
            if user is None:
                self._send(401, {'error': '로그인한 뒤 코딩 지침을 개선하고 새 항목으로 저장할 수 있어요.'})
                return
            if len(parts) == 5 and parts[4] == 'recent' and body is None:
                self._send(200, {'jobs': CODING_OPTIMIZATIONS.list_for(user.id)})
                return
            if len(parts) == 4 and body is not None:
                draft = coding_draft(body.get('profile'))
                kind = coding_optimization_kind(draft['profile'])
                if draft['prompt'] != body.get('originalPrompt'):
                    raise ValueError('선택과 현재 프롬프트가 달라요. 지침을 다시 만든 뒤 개선해 주세요.')
                if not environments[kind]['enabled']:
                    raise ValueError(environments[kind]['reason'])
                run = optimize_fastapi if kind == 'fastapi' else optimize_coding
                job = CODING_OPTIMIZATIONS.start(user.id, draft['profile'],
                    run=lambda profile, progress: run(profile, task_model=CODING_MODEL,
                        reflection_model=service.REFLECTION_MODEL, progress=progress),
                    consume=lambda: _take(DAILY_OPTIMIZATIONS, '최적화'), describe_error=service.describe_api_error)
                self._send(202, {'job': job})
                return
            if len(parts) == 5 and body is None:
                self._send(200, {'job': CODING_OPTIMIZATIONS.get(user.id, parts[4])})
                return
            if len(parts) == 6 and parts[5] == 'save' and body is not None:
                # Only the server-held result is saved. Ignore client prompt/report/owner fields.
                item = CODING_OPTIMIZATIONS.save(user.id, parts[4], body.get('title'), PERSONAL_PROMPTS, body.get('humanReview'))
                self._send(201, {'preference': item})
                return
            raise LookupError('찾을 수 없는 개선 경로입니다.')
        except LookupError as exc:
            self._send(404, {'error': str(exc)})
        except (ValueError, TypeError, KeyError) as exc:
            self._send(400, {'error': str(exc)})
        except Exception as exc:
            self._send(500, {'error': service.describe_api_error(exc)})

    def _coding_workflow(self, path: str, body: dict | None = None) -> None:
        """Model-free coding guides, export previews and private work measurements."""
        user = self._current_user()
        parts = path.removeprefix("/api/coding-work/").split("/")
        try:
            if body is not None and parts == ["exports"]:
                self._send(200, {"export": export_preview(body)})
                return
            if user is None:
                self._send(401, {"error": "팀 기준과 작업 비교를 보관하려면 로그인해 주세요."})
                return

            def resolved():
                if body.get("preferenceId"):
                    item = PERSONAL_PROMPTS.get(user.id, body["preferenceId"])
                    if expected_revision(body.get("preferenceRevision")) != item["revision"]:
                        raise PromptConflict("저장한 지침이 바뀌었습니다. 다시 열어 주세요.")
                    if not item.get("coding_profile_matches"):
                        raise ValueError("수정한 지침은 현재 설정과 다릅니다. 설정으로 새 지침을 만들어 주세요.")
                    if body.get("teamSelection"):
                        return CODING_GUIDES.resolve(user.id, item["coding_profile"], body["teamSelection"])
                    draft = {"profile": item["coding_profile"], "prompt": item["prompt"],
                             "team_context": item.get("coding_team_context")}
                    return {**draft, "snapshot": fingerprint(draft)}
                return CODING_GUIDES.resolve(user.id, body.get("profile"), body.get("teamSelection"))

            if body is None:
                if parts == ["trials"]:
                    self._send(200, {"trials": CODING_TRIALS.list(user.id)})
                    return
                if len(parts) == 2 and parts[0] == "trials":
                    self._send(200, {"trial": CODING_TRIALS.get(user.id, parts[1])})
                    return
                if len(parts) == 2 and parts[0] == "teams":
                    self._send(200, {"team": CODING_GUIDES.get(parts[1], user.id)})
                    return
            elif parts == ["teams"]:
                team_result = CODING_GUIDES.create(user, body.get("name"), body.get("profile"), body.get("rules", []))
                self._send(201, {"team": team_result})
                return
            elif len(parts) == 3 and parts[0] == "teams":
                if parts[2] == "join":
                    result = CODING_GUIDES.join(user, parts[1])
                elif parts[2] == "update":
                    result = CODING_GUIDES.update(user.id, parts[1], body.get("revision"), body.get("profile"), body.get("rules", []))
                else:
                    raise ValueError("지원하지 않는 팀 작업입니다.")
                self._send(200, {"team": result})
                return
            elif parts in (["resolve"], ["save"], ["trials"]):
                draft = resolved()
                if parts == ["resolve"]:
                    self._send(200, {"draft": draft})
                else:
                    if body.get("snapshot") != draft["snapshot"]:
                        raise PromptConflict("선택한 지침이 바뀌었습니다. 미리 보기를 다시 확인해 주세요.")
                    if parts == ["save"]:
                        saved = PERSONAL_PROMPTS.create(user.id, {"title": body.get("title"), "domainKey": "coding",
                            "prompt": draft["prompt"], "codingProfile": draft["profile"], "note": body.get("note", "")},
                            team_context=draft["team_context"])
                        self._send(201, {"preference": saved})
                    else:
                        self._send(201, {"trial": CODING_TRIALS.create(user.id, body, draft)})
                return
            elif len(parts) == 3 and parts[0] == "trials" and parts[2] in ("timer", "result", "preference", "delete"):
                self._send(200, {"trial": CODING_TRIALS.change(user.id, parts[1], body, parts[2])})
                return
            self._send(404, {"error": "찾을 수 없는 코딩 작업 경로입니다."})
        except PromptConflict as exc:
            self._send(409, {"error": str(exc)})
        except LookupError as exc:
            self._send(404, {"error": str(exc)})
        except PermissionError as exc:
            self._send(403, {"error": str(exc)})
        except (ValueError, TypeError) as exc:
            self._send(400, {"error": str(exc)})

    def _personal_prompts(self, path: str, body: dict | None = None) -> None:
        user = self._current_user()
        if user is None:
            self._send(401, {"error": "로그인하면 내 선호 보관함에 저장하고 다시 열 수 있습니다."})
            return
        parts = path.split("/")
        try:
            if len(parts) == 3:
                if body is None:
                    self._send(200, {"preferences": PERSONAL_PROMPTS.list_for(user.id)})
                else:
                    self._send(201, {"preference": PERSONAL_PROMPTS.create(user.id, body)})
                return
            if len(parts) == 4 and body is None:
                self._send(200, {"preference": PERSONAL_PROMPTS.get(user.id, parts[3])})
                return
            if len(parts) == 5 and body is not None:
                prompt_id, action = parts[3:]
                if action == "update":
                    self._send(200, {"preference": PERSONAL_PROMPTS.update(user.id, prompt_id, body)})
                    return
                if action == "delete":
                    PERSONAL_PROMPTS.delete(user.id, prompt_id, body.get("revision"))
                    self._send(200, {"ok": True})
                    return
                if action in ("remix-preview", "remix-save", "restore-preview", "restore-save"):
                    item = PERSONAL_PROMPTS.get(user.id, prompt_id)
                    if item["revision"] != expected_revision(body.get("revision")):
                        raise PromptConflict("저장한 지침이 바뀌었습니다. 다시 열고 선택을 확인해 주세요.")
                    domain = service.load_domain_for(_domain_path(item["domain_key"]))
                    draft = (restore_saved_prompt(item, domain, body.get("restoreAxes")) if action.startswith("restore-")
                             else remix_saved_prompt(item, domain, body.get("choices")))
                    if action.endswith("-preview"):
                        self._send(200, {"draft": draft})
                        return
                    if draft["snapshot"] != body.get("draftSnapshot"):
                        raise PromptConflict("선택이 바뀌었습니다. 새 조합 미리 보기를 다시 확인해 주세요.")
                    title = body.get("title")
                    if isinstance(title, str) and title.strip() == item["title"]:
                        raise ValueError("기존 작업용과 구분할 수 있게 다른 이름을 붙여 주세요.")
                    saved = PERSONAL_PROMPTS.create(user.id, {"title": title, "note": body.get("note", ""),
                        "domainKey": item["domain_key"], "prompt": draft["prompt"]}, provenance=draft["provenance"])
                    self._send(201, {"preference": saved})
                    return
                if action in ("compare-team", "compose-task", "save-task"):
                    item = PERSONAL_PROMPTS.get(user.id, prompt_id)
                    if item.get("coding_profile"):
                        raise ValueError("직접 설정한 개발 지침은 개인용으로 재사용합니다. 현재 팀 비교는 React 예시 비교 지침만 지원합니다.")
                    if item["revision"] != expected_revision(body.get("revision")):
                        raise PromptConflict("저장된 지침이 바뀌었습니다. 다시 열어 확인한 뒤 비교해 주세요.")
                    code = body.get("teamCode")
                    if not isinstance(code, str) or not 3 <= len(code) <= 32:
                        raise ValueError("초대 링크에서 확인한 팀 코드를 넣어 주세요.")
                    TEAMS.require_read(code, user.id)
                    domain_key, members = TEAMS.get(code)
                    if domain_key not in _team_domains(item["domain_key"]):
                        raise ValueError("같은 종류의 지침끼리 비교할 수 있어요. 코딩과 문서 요약 분류를 확인해 주세요.")
                    domain = service.load_domain_for(_domain_path(item["domain_key"]))
                    comparison = compare_preferences(item, domain, code, TEAMS.name_for(code), members, body.get("language") or None)
                    if action in ("compose-task", "save-task"):
                        if comparison["team_snapshot"] != body.get("teamSnapshot"):
                            raise PromptConflict("팀 기준이 바뀌었습니다. 팀 기준을 새로 확인한 뒤 다시 골라 주세요.")
                        draft = compose_task_prompt(item, domain, comparison, body.get("choices"))
                        if action == "save-task":
                            if draft["snapshot"] != body.get("taskSnapshot"):
                                raise PromptConflict("이번 작업의 선택이 바뀌었습니다. 작업용 지침을 다시 만든 뒤 저장해 주세요.")
                            saved = PERSONAL_PROMPTS.create(user.id, {"title": body.get("title"), "note": body.get("note", ""),
                                                                     "domainKey": item["domain_key"], "prompt": draft["prompt"]},
                                                            provenance=draft["provenance"])
                            self._send(201, {"preference": saved})
                            return
                        self._send(200, {"draft": draft})
                        return
                    self._send(200, {"comparison": comparison})
                    return
                if action == "run":
                    item = PERSONAL_PROMPTS.get(user.id, prompt_id)
                    if item["revision"] != expected_revision(body.get("revision")):
                        raise PromptConflict("저장된 지침이 바뀌었습니다. 다시 열어 확인한 뒤 실행해 주세요.")
                    task = body.get("task")
                    if not isinstance(task, str) or not task.strip() or len(task) > 12_000:
                        raise ValueError("새 작업 내용은 1~12,000자로 적어 주세요.")
                    basis = body.get("basis", "personal")
                    prompt = item["prompt"]
                    team_code = None
                    team_snapshot = None
                    task_snapshot = None
                    if basis not in ("personal", "team", "custom"):
                        raise ValueError("개인용·팀용 또는 이번 작업용 지침을 선택해 주세요.")
                    if basis in ("team", "custom"):
                        if item.get("coding_profile"):
                            raise ValueError("직접 설정한 개발 지침에는 React 팀 기준을 적용할 수 없습니다. 개인용으로 실행해 주세요.")
                        team_code = body.get("teamCode")
                        if not isinstance(team_code, str) or not 3 <= len(team_code) <= 32:
                            raise ValueError("팀을 먼저 확인해 주세요.")
                        TEAMS.require_read(team_code, user.id)
                        domain_key, members = TEAMS.get(team_code)
                        if domain_key not in _team_domains(item["domain_key"]):
                            raise ValueError("이 작업과 같은 분류의 팀 기준을 골라 주세요.")
                        domain = service.load_domain_for(_domain_path(item["domain_key"]))
                        current = team_basis(domain, team_code, members, body.get("teamLanguage"))
                        if current["snapshot"] != body.get("teamSnapshot"):
                            raise PromptConflict("팀 기준이 바뀌었습니다. 팀 기준을 새로 확인한 뒤 다시 실행해 주세요.")
                        prompt, team_snapshot = current["prompt"], current["snapshot"]
                        if basis == "custom":
                            comparison = compare_preferences(item, domain, team_code, TEAMS.name_for(team_code), members, body.get("teamLanguage"))
                            draft = compose_task_prompt(item, domain, comparison, body.get("choices"))
                            if draft["snapshot"] != body.get("taskSnapshot"):
                                raise PromptConflict("이번 작업의 선택이 바뀌었습니다. 작업용 지침을 다시 만들어 주세요.")
                            prompt, task_snapshot = draft["prompt"], draft["snapshot"]
                    model = CODING_MODEL if item["domain_key"] == "coding" else DEFAULT_MODEL
                    if not LIVE or not _live_key_available(model):
                        raise ValueError("AI 실행은 실제 생성 모드에서만 사용할 수 있습니다. 준비한 요청문을 복사해 다른 AI에서 사용할 수 있어요.")
                    _take(DAILY_PREFERENCE_RUNS, "보관한 지침으로 실행")
                    try:
                        output = service.generator.generate_with_prompt(prompt, task.strip(), model=model)
                    except Exception as exc:
                        self._send(502, {"error": service.describe_api_error(exc)})
                        return
                    self._send(200, {"output": output, "model": model, "revision": item["revision"], "preference_id": item["id"],
                                     "basis": basis, "team_code": team_code, "team_snapshot": team_snapshot, "task_snapshot": task_snapshot})
                    return
            self._send(404, {"error": "찾을 수 없는 경로입니다."})
        except PromptConflict as exc:
            self._send(409, {"error": str(exc)})
        except LookupError:
            self._send(404, {"error": "보관한 프롬프트를 찾을 수 없습니다."})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})

    def _workspace_store(self, handle, path: str) -> None:
        """저장소 경로 공통 처리. 로그인이 없으면 401, 없는(또는 남의) 프로젝트·버전은
        404, 형식 오류는 400."""
        parts = path.split("/")
        if len(parts) > 3 and parts[3] != "projects":
            self._send(404, {"error": "찾을 수 없는 경로입니다."})
            return
        user = self._current_user()
        if user is None:
            self._send(401, {"error": "로그인이 필요합니다. 저장과 다시 열기는 로그인한 뒤에 쓸 수 있습니다."})
            return
        try:
            self._send(200, handle(user, parts))
        except PermissionError as exc:
            self._send(403, {"error": str(exc)})
        except (KeyError, LookupError):
            self._send(404, {"error": "저장된 프로젝트나 버전을 찾을 수 없습니다."})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})

    def _start_session(self, body: dict[str, Any]) -> None:
        from summary_input_policy import SUMMARY_DOMAINS, validate_summary_source

        domain_key = str(body.get("domainKey", "coding"))
        domain_path = _domain_path(domain_key)
        session_model = CODING_MODEL if domain_key == "coding" else DEFAULT_MODEL
        source_text = (validate_summary_source(body.get("sourceText")) if domain_key in SUMMARY_DOMAINS
                       else str(body.get("sourceText", "")).strip()[:12_000])
        if not source_text:
            raise ValueError("sourceText가 필요합니다.")
        with SESSIONS_LOCK:
            if self._session_token() and self._comparison_owner() is None:
                self._send(401, {"error": "로그인이 만료되었습니다. 다시 로그인해 주세요.",
                                 "code": "comparison_unavailable"})
                return
            owner, cookies = self._comparison_start_owner()
        demo_mode = True
        demo_reason = "live_disabled" if not LIVE else None
        if LIVE:
            if not _live_key_available(session_model):
                demo_reason = "api_key_missing"
            elif LIVE_SESSIONS.try_consume(_subject()) is None:
                demo_mode = False
            else:
                demo_reason = "daily_limit"
                print("[session] 오늘 실제 생성 상한에 도달해 데모로 진행한다", flush=True)
        args = dict(
            source_text=source_text,
            domain_key=domain_key,
            domain_path=domain_path,
            # 모델은 서버가 정한다 (요청 본문의 model 은 무시). 브라우저가
            # 고르게 두면 누구든 비싼 모델 이름으로 서버 키를 쓸 수 있다.
            model=session_model,
            coding_escalation_model=(
                CODING_ESCALATION_MODEL if domain_key == "coding" else None
            ),
            total_rounds=min(max(int(body.get("totalRounds", service.TOTAL_ROUNDS)), 1), 8),
            # 템플릿 라이브러리의 "내 방식으로 바꾸기". 없는 id·다른 도메인은 400.
            template_id=(str(body["templateId"]) if body.get("templateId") else None),
        )
        try:
            state = service.start_session(demo_mode=demo_mode, **args)
        except Exception as exc:  # noqa: BLE001 - 실제 호출 실패는 데모로 내린다
            if demo_mode:
                raise
            _log_live_failure(exc)
            state = service.start_session(demo_mode=True, **args)
            demo_reason = "generation_failed"
        if state.demo_mode:
            state.demo_reason = demo_reason
        print(f"[session] {domain_key} mode={'demo' if state.demo_mode else 'live'}", flush=True)
        with SESSIONS_LOCK:
            new_guest = getattr(self, "_new_comparison_owner", None)
            owner_valid = self._comparison_owner() == owner or (
                new_guest == owner and owner.removeprefix("guest:") in COMPARISON_GUESTS)
            if not owner_valid:
                self._comparison_missing()
                return
            _remember_session(state, owner=owner)
        self._send(201, {"session": _state_payload(state)}, cookies=cookies)

    def _submit_choice(self, session_id: str, body: dict[str, Any]) -> None:
        chosen = str(body.get("chosen", ""))
        pair_id = str(body.get("pairId", ""))
        with SESSIONS_LOCK:
            state = self._comparison_state(session_id)
        if state is None:
            self._comparison_missing()
            return
        if state.optimize_status == "running":
            raise service.StaleChoiceError("최적화 중에는 선택을 변경할 수 없습니다.")
        try:
            updated = service.submit_choice(state, pair_id, chosen)
        except service.StaleChoiceError:
            raise
        except Exception as exc:  # noqa: BLE001 - 실제 호출 실패는 데모로 내린다
            if state.demo_mode:
                raise
            # 중간에 키가 만료되거나 한도에 걸려도 지금까지의 선택은 살린다.
            _log_live_failure(exc)
            updated = service.submit_choice(
                replace(state, demo_mode=True, demo_reason="generation_failed"), pair_id, chosen
            )
        if not self._comparison_save(state, updated):
            return
        self._send(200, {"session": _state_payload(updated)})

    def _undo_choice(self, session_id: str) -> None:
        """마지막 선택을 되돌린다. 후보는 캐시에 있으므로 모델을 다시 부르지 않는다
        (실제 생성 모드에서도 같은 프롬프트·원문이라 캐시를 탄다)."""
        with SESSIONS_LOCK:
            state = self._comparison_state(session_id)
        if state is None:
            self._comparison_missing()
            return
        if state.optimize_status == "running":
            raise service.StaleChoiceError("최적화 중에는 선택을 변경할 수 없습니다.")
        updated = service.undo_choice(state)
        if not self._comparison_save(state, updated):
            return
        with SESSIONS_LOCK:
            OPTIMIZE_REPORTS.pop(session_id, None)
        self._send(200, {"session": _state_payload(updated)})

    def _join_team(self, code: str, body: dict[str, Any]) -> None:
        """끝난 세션의 선택 기록을 팀에 더한다. 원문은 넘기지 않는다."""
        with SESSIONS_LOCK:
            state = self._comparison_state(str(body.get("sessionId", "")))
            if state is None:
                self._comparison_missing()
                return
            if not state.done:
                raise ValueError("선택을 모두 마친 뒤에 팀에 더할 수 있습니다.")
            # Keep authorization and team mutation atomic against logout/expiry cleanup.
            user = self._current_user()
            TEAMS.add(code, state.domain_key, str(body.get("name", "")), state.history,
                      user_id=user.id if user else None, username=user.username if user else None,
                      require_existing=user is None or body.get("requireExisting") is True,
                      compatible_domains=_team_domains(state.domain_key))
        self._send(200, {"team": _team_payload(code, user.id if user else None)})

    def _start_optimize(self, session_id: str) -> None:
        """GEPA 최적화를 백그라운드로 시작하고 바로 돌려준다.

        수십 초 걸리므로 요청을 붙잡고 있지 않는다. 진행률과 결과는
        세션 상태(optimize_status/optimize_progress/prompt)에 쓰고, 프론트는
        GET /api/sessions/<id> 로 폴링한다. Streamlit 결과 화면의 긴
        프롬프트가 이 단계의 산출물이다 - 이 경로가 없으면 React 화면은
        축 문구를 이어 붙인 시드 프롬프트에서 끝난다.
        """
        with SESSIONS_LOCK:
            state = self._comparison_state(session_id)
            if state is None:
                self._comparison_missing()
                return
            if not state.done:
                raise ValueError("선택을 모두 마친 뒤에 최적화할 수 있습니다.")
            if state.demo_mode:
                raise ValueError("데모 모드에서는 최적화할 수 없습니다. 서버를 PPT_LIVE=1 로 켜 주세요.")
            if state.optimize_status == "running":
                self._send(202, {"session": _state_payload(state)})
                return
            if OPTIMIZE_RUNS.get(session_id, 0) >= MAX_OPTIMIZATIONS_PER_SESSION:
                raise ValueError(f"세션당 최적화는 {MAX_OPTIMIZATIONS_PER_SESSION}회까지입니다.")
            # 거부될 요청이 횟수만 깎지 않게, 최적화할 기준이 있는지 차감 전에 본다.
            service.check_optimizable(service.current_estimate(state)[1])
            _take(DAILY_OPTIMIZATIONS, "최적화")
            OPTIMIZE_RUNS[session_id] = OPTIMIZE_RUNS.get(session_id, 0) + 1
            state.optimize_status = "running"
            state.optimize_progress = 0.0

        def progress(value: float) -> None:
            state.optimize_progress = value

        def work() -> None:
            print(f"[optimize] {state.domain_key} 시작", flush=True)
            try:
                report: dict = {}
                domain, _ = service.current_estimate(state)
                # 화면 기본값과 같은 언어의 프롬프트에서 출발한다.
                language = _prompt_languages(domain, state.template_id)[0]
                optimized = service.optimize(state, on_progress=progress, report=report, language=language)
                with SESSIONS_LOCK:
                    # An expired/logged-out session must never be resurrected by a worker.
                    if SESSIONS.get(session_id) is not state:
                        return
                    if time.monotonic() >= SESSION_STARTED[session_id] + SESSION_TTL_SECONDS:
                        _drop_session(session_id)
                        return
                    OPTIMIZE_REPORTS[state.session_id] = report
                    state.prompt = optimized
                    state.optimize_status = "done"
                print(f"[optimize] {state.domain_key} 완료 ({len(optimized)}자)", flush=True)
            except Exception as exc:  # noqa: BLE001 - 실패해도 시드 프롬프트는 남는다
                state.optimize_status = "error"
                print(f"[optimize] 실패: {type(exc).__name__} (예외 원문 생략)", flush=True)

        threading.Thread(target=work, daemon=True).start()
        self._send(202, {"session": _state_payload(state)})

    def log_message(self, format: str, *args: Any) -> None:
        # 기본 access log는 터미널을 지나치게 채우므로 필요한 오류만 앱에서 본다.
        return


def _log_live_failure(exc: Exception) -> None:
    """실제 호출 실패는 서버 터미널에만 남긴다. 응답으로 돌려주면 공급자
    에러 문구(키 일부, 계정 정보)가 브라우저까지 간다."""
    print(f"[live] 실제 생성 실패, 데모로 전환: {type(exc).__name__} (예외 원문 생략)", flush=True)


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), ApiHandler)
    print(f"Preference Prompt API listening on http://{HOST}:{PORT}")
    if LIVE:
        key = "있음" if os.environ.get("OPENAI_API_KEY") else "없음 - 호출이 실패해 데모로 내려간다"
        print(f"mode: live (model={DEFAULT_MODEL}, API 키 {key}, 하루 {LIVE_SESSIONS.limit}세션)")
    else:
        print("mode: demo (규칙 기반 후보. 실제 생성은 PPT_LIVE=1 로 켠다)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nPreference Prompt API stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
