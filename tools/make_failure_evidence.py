"""Run the six failure cases of contracts.md section 5 and save what happened.

Uses only the invented records in examples/, a prepared LLM response and the mock destination.
No LLM call, no WordPress call, no key needed. The output is the same on every run.

Usage:  python tools/make_failure_evidence.py
Writes: examples/failure_evidence/summary.md and one folder per case.
"""
import copy
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import run_flow  # noqa: E402
from destination_client import MockDestination  # noqa: E402
from ledger import Ledger  # noqa: E402

OUT = os.path.join(ROOT, "examples", "failure_evidence")


def example(name):
    with open(os.path.join(ROOT, "examples", name), encoding="utf-8") as f:
        return json.load(f)


class PreparedLLM:
    """Returns prepared responses in order (the last one repeats) and counts the calls."""

    def __init__(self, *responses):
        self.responses = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in responses]
        self.count = 0

    def __call__(self, description, furnishing_text):
        self.count += 1
        return self.responses[min(self.count, len(self.responses)) - 1]


def changed(response, feature, **fields):
    new = copy.deepcopy(response)
    for item in new["features"]:
        if item["feature"] == feature:
            item.update(fields)
    return new


rows = []


def step(folder, what, records, llm, destination, ledger, expected):
    """Run the flow once, save the evidence, check the status and note one summary row."""
    run = run_flow(records, llm, destination, ledger, os.path.join(OUT, folder))
    got = [r["status"] + (f" [{r['reason']}]" if r["reason"] else "") for r in run["results"]]
    ok = got == expected
    rows.append((folder, what, ", ".join(got), llm.count, len(destination.writes), "yes" if ok else "NO"))
    print(f"[{'PASS' if ok else 'FAIL'}] {folder}: {', '.join(got)}  "
          f"(LLM calls {llm.count}, destination writes {len(destination.writes)})")
    return ok


def main():
    valid, invalid, good = example("input_valid.json"), example("input_invalid.json"), example("llm_response.json")
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    results = []

    # 1. Missing required input
    record = copy.deepcopy(valid)
    del record["description"]
    results.append(step("case_1_missing_input", "Record without a description", [record],
                        PreparedLLM(good), MockDestination(), Ledger(), ["rejected_input [missing_field]"]))

    # 2. Invalid input type
    results.append(step("case_2_invalid_input_type", 'Area given as the text "ca. 85 qm"', [invalid],
                        PreparedLLM(good), MockDestination(), Ledger(), ["rejected_input [wrong_type]"]))

    # 3. Invalid LLM JSON
    results.append(step("case_3_invalid_llm_json", "LLM answers twice with plain text, not JSON", [valid],
                        PreparedLLM("Gern! Die Wohnung hat Parkett."), MockDestination(), Ledger(),
                        ["rejected_llm_output [invalid_json]"]))

    # 4. Missing or invalid LLM field
    results.append(step("case_4a_invalid_llm_value", 'LLM uses the value "maybe", which is not allowed', [valid],
                        PreparedLLM(changed(good, "parquet", value="maybe")), MockDestination(), Ledger(),
                        ["rejected_llm_output [invalid_value]"]))
    results.append(step("case_4b_invented_quote", "LLM says yes with a quote that is not in the text", [valid],
                        PreparedLLM(changed(good, "intercom", quote="Video-Gegensprechanlage")),
                        MockDestination(), Ledger(), ["tagged_with_review"]))

    # 5. Destination failure, then a later run with the destination working again
    ledger = Ledger()
    results.append(step("case_5a_destination_fails", "Destination answers HTTP 503", [valid],
                        PreparedLLM(good), MockDestination(fail_status=503), ledger,
                        ["destination_error [HTTP 503]"]))
    results.append(step("case_5b_next_run_after_failure", "Same record again, destination works", [valid],
                        PreparedLLM(good), MockDestination(), ledger, ["tagged_with_review"]))

    # 6. Duplicate source record
    ledger = Ledger()
    results.append(step("case_6a_first_run", "Record processed for the first time", [valid],
                        PreparedLLM(good), MockDestination(), ledger, ["tagged_with_review"]))
    results.append(step("case_6b_same_record_again", "Same record and same text in a second run", [valid],
                        PreparedLLM(good), MockDestination(), ledger, ["skipped_duplicate"]))

    lines = ["# Failure cases: saved evidence", "",
             "Made by `python tools/make_failure_evidence.py`. It uses only the invented records in `examples/`, "
             "a prepared LLM response and the mock destination. No LLM call and no WordPress call is made.", "",
             "Each folder holds the full record of that run: input, raw LLM response, validation result, "
             "output record and destination calls.", "",
             "| Folder | What happens | Status | LLM calls | Destination writes | As expected |",
             "|---|---|---|---|---|---|"]
    lines += [f"| `{r[0]}` | {r[1]} | `{r[2]}` | {r[3]} | {r[4]} | {r[5]} |" for r in rows]
    lines += ["", "Notes:", "",
              "- Case 3: two LLM calls, the first try and the one allowed retry.",
              "- Case 4b: only the feature with the invented quote loses its tag (reason `quote_not_found`). "
              "The other features keep theirs.",
              "- Case 5: after the failure nothing is marked as done, so the next run processes the record again.",
              "- Case 6: the second run makes no LLM call and no write.", ""]
    with open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"\n{sum(results)} of {len(results)} steps as expected. Summary: examples/failure_evidence/summary.md")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
