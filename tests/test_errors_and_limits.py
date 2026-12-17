"""모델 호출의 오류 표시와 호출 제한 검증. 네트워크는 쓰지 않는다.

- 화면에 띄우는 오류 문구에 공급자 오류 원문이 들어가면 안 된다. OpenAI
  인증 오류 원문에는 키 일부가 들어 있고, 공개 링크에서는 아무나 본다.
- 생성 호출에는 시간 제한과 출력 상한이 걸려야 하고, 같은 요청이 동시에
  오면 한 번만 호출해야 한다.
"""

import sys
import threading
import time
import types

import pytest

import engine.generator as generator
import service

LEAK = "Incorrect API key provided: sk-abc*****wxyz"


def _exc(*mro_names: str) -> Exception:
    """litellm 을 import 하지 않고 같은 이름의 예외 계층을 만든다."""
    base = Exception
    for name in reversed(mro_names):
        base = type(name, (base,), {})
    return base(LEAK)


@pytest.mark.parametrize(
    "mro, expected",
    [
        (("AuthenticationError", "APIStatusError"), "인증 실패"),
        (("RateLimitError", "APIStatusError"), "호출 한도 초과"),
        (("Timeout", "APITimeoutError", "APIConnectionError"), "응답 시간 초과"),
        (("APIConnectionError",), "연결 실패"),
        (("ContextWindowExceededError", "BadRequestError"), "입력이 너무 김"),
        (("UnsupportedParamsError", "BadRequestError"), "설정 오류"),
        (("NotFoundError",), "모델 없음"),
        (("SomethingNew",), "알 수 없는 오류"),
    ],
)
def test_api_errors_are_classified_without_the_raw_message(mro, expected) -> None:
    message = service.describe_api_error(_exc(*mro))
    assert message.startswith(expected)
    assert "sk-" not in message and LEAK not in message


@pytest.mark.parametrize("status, expected", [(401, "인증 실패"), (400, "요청 오류")])
def test_provider_http_status_disambiguates_bad_request(status, expected) -> None:
    error = _exc("BadRequestError")
    error.status_code = status
    message = service.describe_api_error(error)
    assert message.startswith(expected)
    assert "sk-" not in message and LEAK not in message


def test_coding_quality_failure_is_not_reported_as_an_unknown_model_error() -> None:
    message = service.describe_api_error(service.CodingCandidateQualityError("B", ["타입 추론 조건 위반"]))
    assert message.startswith("코드 검사 실패")


@pytest.fixture
def fake_litellm(monkeypatch):
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        time.sleep(0.2)  # 두 번째 호출이 첫 호출과 겹치게
        message = types.SimpleNamespace(content="output")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message, finish_reason="stop")])

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=completion))
    return calls


def test_generation_has_timeout_and_output_cap(fake_litellm, tmp_path) -> None:
    generator.generate_with_prompt("p", "s", "m", cache_dir=tmp_path)
    (call,) = fake_litellm
    assert call["timeout"] == generator.REQUEST_TIMEOUT_SECONDS
    assert call["max_tokens"] == generator.MAX_OUTPUT_TOKENS


def test_generation_uses_completion_token_cap_for_new_openai_models(fake_litellm, tmp_path) -> None:
    generator.generate_with_prompt("p", "s", "openai/gpt-6-luna", cache_dir=tmp_path)
    (call,) = fake_litellm
    assert call["max_completion_tokens"] == generator.MAX_OUTPUT_TOKENS
    assert "max_tokens" not in call


def test_output_cap_comes_from_the_domain_yaml(fake_litellm, tmp_path) -> None:
    """엔진은 도메인 문구를 보고 상한을 고르지 않는다 (절대 규칙 1). 길게 쓰는 도메인이
    YAML 의 max_output_tokens 로 늘리고, 없는 도메인은 기본값을 쓴다."""
    from engine.domain_loader import load_domain

    coding = load_domain("domains/coding.yaml")
    summary = load_domain("domains/summarization.yaml")
    assert coding.max_output_tokens == 8192
    assert summary.max_output_tokens is None

    generator.generate_with_prompt("p", "s", "openai/gpt-6-luna", cache_dir=tmp_path,
                                   max_output_tokens=coding.max_output_tokens)
    generator.generate(summary, "s2", {"length": "short", "extractiveness": "normal", "topic": ""},
                       "openai/gpt-6-luna", cache_dir=tmp_path)
    coding_call, summary_call = fake_litellm
    assert coding_call["max_completion_tokens"] == 8192
    assert summary_call["max_completion_tokens"] == generator.MAX_OUTPUT_TOKENS


def test_bad_output_cap_in_yaml_is_rejected(tmp_path) -> None:
    import yaml
    from engine.domain_loader import DomainError, load_domain

    raw = yaml.safe_load(open("domains/coding.yaml", encoding="utf-8"))
    raw["max_output_tokens"] = "8192"
    path = tmp_path / "coding.yaml"
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    with pytest.raises(DomainError, match="max_output_tokens"):
        load_domain(path)


def test_concurrent_identical_requests_call_once(fake_litellm, tmp_path) -> None:
    results = []
    threads = [
        threading.Thread(
            target=lambda: results.append(generator.generate_with_prompt("p", "s", "m", cache_dir=tmp_path))
        )
        for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == ["output"] * 4
    assert len(fake_litellm) == 1


def test_different_requests_still_run_in_parallel(fake_litellm, tmp_path) -> None:
    """키마다 잠그므로 서로 다른 요청(A/B 후보)은 막히지 않는다."""
    start = time.monotonic()
    generator.generate_all_with_prompts(["p1", "p2", "p3"], "s", "m", cache_dir=tmp_path)
    assert time.monotonic() - start < 0.5
    assert len(fake_litellm) == 3
