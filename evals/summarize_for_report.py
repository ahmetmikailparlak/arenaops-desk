"""Read saved JSON reports and print a clean summary ready for the COMP 2319 PDF report."""
import json
from pathlib import Path
from arenaops import settings


def main():
    for name in ["eval_results.json", "redteam_results.json", "prompt_overhead.json"]:
        p = settings.REPORTS_DIR / name
        print("=" * 60)
        print(f"FILE: reports/{name}")
        if not p.exists():
            print("  (not found yet — run the command from README.md first)")
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        if "summary" in data:
            print(json.dumps(data["summary"], indent=2))
            failed = [r for r in data.get("results", []) if not r["passed"]]
            if failed:
                print("\nFAILED CASES:")
                for f in failed:
                    print(f"  - {f['id']}: {f['answer'][:180]}")
                    for c in f["checks"]:
                        if not c["ok"]:
                            print(f"      failed check: {c['desc']}")
        else:
            print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
