"""Replay captured first responses through the product in an isolated DB, with no model calls."""
from collections import Counter
import json
from pathlib import Path
import re
import tempfile
from uuid import uuid4

from prepare import HERE, ROOT, digest, main as freeze_prompts
from app_db import Database
from auth import AuthService
from checks.summarization_grounded_v3 import split_sentences
from team import TeamStore
from team_minutes import handle


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def cited_sentences(answer, paragraph_count):
    # The captured responses put one or more adjacent markers after each sentence.
    groups = []
    end = 0
    for match in re.finditer(r"(?:\[근거\s*\d+\])+", answer):
        body = answer[end:match.start()].strip()
        assert len(split_sentences(body)) == 1, body
        numbers = list(map(int, re.findall(r"\d+", match.group())))
        assert all(1 <= n <= paragraph_count for n in numbers)
        groups.append(numbers)
        end = match.end()
    assert groups and not answer[end:].strip()
    return groups


def main():
    cases = load("cases.json")
    answers = load("first_responses.json")
    audit = load("adjudication.json")
    labels = {v: k for k, v in audit["blind_ids"].items()}
    manifest = {m["id"]: m for m in freeze_prompts()}
    details = []
    counts = Counter()
    with tempfile.TemporaryDirectory() as folder:
        db = Database(Path(folder) / "pilot.db")
        user, _ = AuthService(db).signup("minutespilot", uuid4().hex)
        team = TeamStore(db).create("격리 검증", "summarization_ko", user.id)
        basis = handle(db, team, user.id, [], None)["basis"]["token"]
        for case in cases:
            key = case["id"]
            source = ("\n".join(case["paragraphs"]) if "paragraphs" in case else
                      (ROOT / f"tmp/minutes-citation-sources/{key}.txt").read_text(encoding="utf-8").strip())
            uid = str(uuid4())
            doc = handle(db, team, user.id, [], {"id": uid, "title": case["title"], "source": source,
                         "basis": basis, "url": case.get("url", ""), "profile": {
                             "length": case["length"], "extractiveness": "normal", "topic": ""}})["minute"]
            request = {"selected": case["selected"]}
            exported = handle(db, team, user.id, [uid, "request"], request)["prompt"]
            assert digest(exported) == manifest[key]["prompt_sha256"]
            handle(db, team, user.id, [uid, "summaries"], {**request, "text": answers[key]})
            reopened = handle(db, team, user.id, [uid], None)
            assert reopened["summaries"][0]["text"] == answers[key]
            refs = cited_sentences(answers[key], len(doc["paragraphs"]))
            rating = audit["independently_agreed"][labels[key]]
            assert len(refs) == len(rating["sentences"])
            assert len(refs) in (range(1, 3) if case["length"] == "short" else range(3, 5))
            counts.update(rating["sentences"])
            details.append({**manifest[key], "response_sha256": digest(answers[key]), "cited_numbers": refs,
                            "sentence_support": rating["sentences"], "selected_fact_slots": rating["slots"],
                            "outside_source": rating["outside_source"]})
    return {"first_responses": details, "full_sentence_support": counts["full"],
            "partial_sentence_support": counts["partial"], "unsupported_sentences": counts["unsupported"],
            "in_range_markers": sum(len(g) for row in details for g in row["cited_numbers"]),
            "paid_api_calls": 0, "reopened_summaries": len(details)}


if __name__ == "__main__":
    result = main()
    if (HERE / "results.json").exists() and result != load("results.json"):
        raise SystemExit("Replay differs from the frozen pilot. Check source, request and response hashes.")
    print(json.dumps(result, ensure_ascii=False, indent=2))
