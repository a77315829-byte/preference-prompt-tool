"""Run the existing Revealed integration scenarios on a disposable offline server."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "2026-11-26-minutes"))
import browser as team_minutes
import space_browser as personal_space

PYTHON = {"team-minutes": team_minutes.verify, "personal-space": personal_space.verify}
JAVASCRIPT = {
    "handoff": "2026-11-12/browser_integration.cjs",
    "summary-policy": "2026-11-12-summary-policy/browser.cjs",
    "prompt-and-coding": "2026-11-17-readiness/browser.cjs",
}


def run(browser, base):
    out = Path(os.environ.get("INTEGRATION_OUT", ROOT / "tmp/integration-20261204-browser")).resolve()
    if not out.is_relative_to(ROOT / "tmp"):
        raise ValueError("Browser outputs must stay in the workspace tmp directory.")
    out.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or list(PYTHON) + list(JAVASCRIPT)
    unknown = set(names) - PYTHON.keys() - JAVASCRIPT.keys()
    if unknown:
        raise ValueError(f"Unknown browser suite: {sorted(unknown)}")

    def run_node(name):
        target = out / name
        target.mkdir(exist_ok=True)
        with (target / "run.log").open("w", encoding="utf-8") as log:
            result = subprocess.run(
                ["node", str(HERE.parent / JAVASCRIPT[name])], cwd=ROOT, stdout=log,
                stderr=subprocess.STDOUT, timeout=150,
                env={**os.environ, "VERIFY_BASE": base, "VERIFY_BROWSER_OUT": str(target)},
            )
        return {"pass": result.returncode == 0, "exit_code": result.returncode}

    results = {}
    for name in names:
        try:
            if name in PYTHON:
                results[name] = {"pass": True, "checks": PYTHON[name](browser, base)}
            else:
                results[name] = run_node(name)
        except Exception as exc:
            results[name] = {"pass": False, "error": str(exc)}
        print(name, "PASS" if results[name]["pass"] else "FAIL", flush=True)
    report = {"suites": results, "passed": all(r["pass"] for r in results.values())}
    (out / "browser-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not report["passed"]:
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    team_minutes.main(run)
