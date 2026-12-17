"""Freeze the exact copyable requests produced by the team-minutes feature, without a model."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from team_minutes import _paragraphs, _request


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    out = ROOT / "tmp/minutes-citation-prompts"
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for case in json.loads((HERE / "cases.json").read_text(encoding="utf-8")):
        key = case["id"]
        source = ("\n".join(case["paragraphs"]) if "paragraphs" in case else
                  (ROOT / f"tmp/minutes-citation-sources/{key}.txt").read_text(encoding="utf-8").strip())
        doc = {"domain": "summarization_ko", "title": case["title"], "source": source,
               "profile": {"length": case["length"], "extractiveness": "normal", "topic": ""},
               "paragraphs": _paragraphs(source)}
        result = _request(doc, {"selected": case["selected"]})
        assert result["status"] == "ready" and result["coverage_policy"] == "all_required"
        prompt = result["prompt"]
        (out / f"{key}.txt").write_text(prompt, encoding="utf-8", newline="\n")
        manifest.append({"id": key, "source_sha256": digest(source), "prompt_sha256": digest(prompt),
                         "paragraph_count": len(doc["paragraphs"]), "selected": case["selected"]})
    return manifest


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
