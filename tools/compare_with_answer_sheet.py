"""Compare one run with the hand-made answer sheet (scope.md, criteria Q1 to Q4).

Reads the evidence files of a run and the answer sheet, matches them by text hash and prints
precision and recall of "yes", hedged statements tagged as "yes", rejected quotes and every
disagreement. Each distinct text counts once, however many properties share it.

The output contains quotes from original listing texts: local use only. The report is saved
inside the run's evidence folder, which is not committed.

Usage:
  python tools/compare_with_answer_sheet.py                      (latest run in evidence/)
  python tools/compare_with_answer_sheet.py --run evidence/20261215-091500-123
"""
import argparse
import glob
import json
import os
import sys

SHORT = {"yes": "yes", "no": "no", "partly_or_on_request": "partly", "not_mentioned": "-"}


def load_run(run_dir):
    """Return {text_hash: {"values": {feature: {...}}, "downgrades": [...], "rejected": reason or None}}."""
    texts, other = {}, {}
    for path in sorted(glob.glob(os.path.join(run_dir, "*.json"))):
        with open(path, encoding="utf-8") as f:
            entry = json.load(f)
        status = entry.get("result", {}).get("status")
        h = (entry.get("input") or {}).get("text_hash")
        if not h or "validation" not in entry:
            other[status] = other.get(status, 0) + 1
            continue
        if h in texts:
            continue  # same text for another property: counted once
        values = {e["feature"]: e for e in (entry.get("output_record") or {}).get("evidence", [])}
        texts[h] = {"values": values, "downgrades": entry["validation"].get("downgrades", []),
                    "rejected": None if entry["validation"]["ok"] else entry["validation"]["reason"]}
    return texts, other


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--run", help="evidence folder of one run (default: the latest in evidence/)")
    parser.add_argument("--sheet", default=os.path.join("samples", "answer_sheet_local_only.json"))
    args = parser.parse_args()

    run_dir = args.run
    if not run_dir:
        runs = sorted(d for d in glob.glob(os.path.join("evidence", "*")) if os.path.isdir(d))
        if not runs:
            sys.exit("No run found in evidence/. Run app.py first.")
        run_dir = runs[-1]
    with open(args.sheet, encoding="utf-8") as f:
        sheet = json.load(f)
    run, other = load_run(run_dir)

    out = []
    say = out.append
    say(f"Run: {run_dir}")
    say(f"Answer sheet: {args.sheet} ({sheet.get('version')})")

    tp = fp = fn = hedged_as_yes = agree = cells = 0
    missing, rejected, disagreements, downgrades, hedge_fixes = [], [], [], [], []
    for text in sheet["texts"]:
        label = f"T{text['text_no']:02d}"
        got = run.get(text["text_hash"])
        if got is None:
            missing.append(label)
            continue
        if got["rejected"]:
            rejected.append(f"{label} ({got['rejected']})")
        for d in got["downgrades"]:
            (hedge_fixes if d["reason"] == "hedged_quote" else downgrades).append((label, d))
        for expected in text["features"]:
            feature = expected["feature"]
            actual = got["values"].get(feature, {"value": "not_mentioned", "quote": None})
            cells += 1
            e, a = expected["value"], actual["value"]
            if e == a:
                agree += 1
            else:
                disagreements.append((label, feature, e, a, expected.get("quote"), actual.get("quote")))
            if a == "yes" and e == "yes":
                tp += 1
            elif a == "yes":
                fp += 1
                hedged_as_yes += e == "partly_or_on_request"
            elif e == "yes":
                fn += 1

    compared = len(sheet["texts"]) - len(missing)
    say(f"Texts compared: {compared} of {len(sheet['texts'])}")
    if missing:
        say("  Not in this run: " + ", ".join(missing))
        say("  (records skipped as duplicates have no result: delete the ledger file in state/ and run again)")
    if other:
        say("  Records without an LLM result: " + ", ".join(f"{n} {s}" for s, n in other.items()))
    if rejected:
        say("  LLM response rejected, counted as nothing found: " + ", ".join(rejected))
    if not compared:
        print("\n".join(out))
        sys.exit(1)

    pct = lambda part, whole: f"{100 * part / whole:.1f}%" if whole else "n/a"
    say("")
    say(f"Q1 precision of yes: {pct(tp, tp + fp)}  ({tp} of {tp + fp} tags are yes in the sheet)   target: at least 95%")
    say(f"Q2 recall of yes:    {pct(tp, tp + fn)}  ({tp} of {tp + fn} sheet yes values were tagged)   target: at least 80%")
    say(f"Q3 hedged statements tagged as yes: {hedged_as_yes}   target: 0")
    say(f"Q4 quotes rejected by the quote check: {len(downgrades)}   (reported, no target)")
    say(f"All four values: {agree} of {cells} cells agree ({pct(agree, cells)})")

    def block(title, rows):
        say("")
        say(f"{title}: {len(rows)}")
        for label, feature, e, a, eq, aq in rows:
            say(f"  {label} {feature}: sheet {SHORT[e]}, system {SHORT[a]}")
            if aq:
                say(f"      system quote: \"{aq}\"")
            if eq:
                say(f"      sheet quote:  \"{eq}\"")

    block("Wrong tags (system yes, sheet not yes) - the costly error",
          [d for d in disagreements if d[3] == "yes"])
    block("Missed tags (sheet yes, system not yes)",
          [d for d in disagreements if d[2] == "yes" and d[3] != "yes"])
    block("Other disagreements (no tag affected)",
          [d for d in disagreements if d[2] != "yes" and d[3] != "yes"])

    say("")
    say(f"Quotes rejected by code: {len(downgrades)}")
    for label, d in downgrades:
        say(f"  {label} {d['feature']}: claimed {SHORT.get(d['claimed_value'], d['claimed_value'])}, {d['reason']}")
        if d.get("quote"):
            say(f"      quote: \"{d['quote']}\" (source: {d.get('source')})")

    say("")
    say(f"Yes changed to partly by code (restricting word in the quote): {len(hedge_fixes)}")
    for label, d in hedge_fixes:
        say(f"  {label} {d['feature']}: \"{d['quote']}\"")

    report = "\n".join(out)
    print(report)
    path = os.path.join(run_dir, "comparison_report.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(report + "\n")
    print(f"\nSaved: {path}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    main()
