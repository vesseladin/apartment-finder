"""Entry point: runs the whole flow for property records from a JSON file or from Propstack.

  python app.py --input examples/input_valid.json --destination mock
  python app.py --input examples/input_valid.json --destination mock --llm-replay examples/llm_response.json
  python app.py --source propstack --ids samples/unit_ids_local_only.txt --destination mock

Flow: load -> validate input -> skip duplicates -> one LLM call per distinct text ->
validate the response -> build the output record -> set tags at the destination.
"""
import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime

from destination_client import MockDestination, WordPressDestination
from input_validation import text_hash, validate_record
from ledger import Ledger
from llm_transform import LLMError, call_llm, model_name
from output_validation import build_output_record, parse_llm_json, success_status, validate_llm_response
from propstack_loader import PropstackError, load_records as load_propstack_records, read_ids
from source_loader import load_records


def run_flow(records, llm, destination, ledger, evidence_dir=None):
    """Run the flow. llm is a function (description, furnishing_text) -> raw response text.

    Returns {"results": one entry per input record, "llm_calls", "llm_retries", "unknown_keys"}.
    """
    results = [None] * len(records)
    evidence = [None] * len(records)
    unknown_keys = set()
    groups = {}  # text hash -> positions of the records that share the text
    seen = set()

    # steps 2 and 3: validate, then skip what was already processed
    for pos, record in enumerate(records):
        ok, errors, unknown = validate_record(record)
        unknown_keys.update(unknown)
        property_id = record.get("id") if isinstance(record, dict) else None
        if not ok:
            results[pos] = {"property_id": property_id, "status": "rejected_input",
                            "reason": errors[0]["reason"], "detail": errors}
            evidence[pos] = {"input_errors": errors}
            continue
        h = text_hash(record["description"], record.get("furnishing_text") or "")
        if ledger.is_done(property_id, h) or (property_id, h) in seen:
            results[pos] = {"property_id": property_id, "status": "skipped_duplicate", "reason": None,
                            "detail": None, "text_hash": h}
            evidence[pos] = {"text_hash": h}
            continue
        seen.add((property_id, h))
        groups.setdefault(h, []).append(pos)

    # steps 4 to 7, once per distinct text
    llm_calls = llm_retries = 0
    for h, positions in groups.items():
        first = records[positions[0]]
        description, furnishing = first["description"], first.get("furnishing_text") or ""

        raw_responses, data = [], None
        for attempt in (1, 2):  # one retry if the response is not JSON
            raw = llm(description, furnishing)
            raw_responses.append(raw)
            if attempt == 1:
                llm_calls += 1
            else:
                llm_retries += 1
            data = parse_llm_json(raw)
            if data is not None:
                break
        if data is None:
            validation = {"ok": False, "reason": "invalid_json", "features": [], "downgrades": []}
        else:
            validation = validate_llm_response(data, description, furnishing)

        for pos in positions:
            record = records[pos]
            entry = {"input": {"id": record["id"], "description": description, "furnishing_text": furnishing,
                               "text_hash": h},
                     "llm_raw_responses": raw_responses,
                     "validation": {k: validation[k] for k in ("ok", "reason", "downgrades")}}
            if not validation["ok"]:
                status, reason, detail = "rejected_llm_output", validation["reason"], None
            else:
                output = build_output_record(record, h, validation["features"])
                sent = destination.apply(output)
                if sent["result"] == "ok":
                    status, reason, detail = success_status(output), None, None
                else:
                    status, reason, detail = sent["result"], sent["detail"], None
                output["status"] = status
                entry["output_record"] = output
                entry["destination"] = sent
                detail = {"tags": output["tags_to_set"],
                          "review": [f"{r['feature']} ({r['reason']})" for r in output["review"]],
                          "downgrades": [f"{d['feature']} ({d['reason']})" for d in validation["downgrades"]]}
            ledger.record(record["id"], h, status)
            results[pos] = {"property_id": record["id"], "status": status, "reason": reason,
                            "detail": detail, "text_hash": h}
            evidence[pos] = entry

    if evidence_dir:
        os.makedirs(evidence_dir, exist_ok=True)
        for pos, entry in enumerate(evidence):
            name = f"{pos + 1:03d}_{results[pos]['property_id']}_{results[pos]['status']}.json"
            with open(os.path.join(evidence_dir, name), "w", encoding="utf-8") as f:
                json.dump({"result": results[pos], **entry}, f, ensure_ascii=False, indent=2)

    return {"results": results, "llm_calls": llm_calls, "llm_retries": llm_retries,
            "unknown_keys": sorted(unknown_keys)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Set feature tags on property listings from their description.")
    parser.add_argument("--source", choices=("file", "propstack"), default="file",
                        help="file: read --input (default). propstack: fetch the units named in --ids, read only")
    parser.add_argument("--input", help="JSON file with one record or a list of records")
    parser.add_argument("--ids", metavar="IDS_OR_FILE",
                        help="propstack source: unit ids, comma-separated, or a text file with one id per line")
    parser.add_argument("--destination", choices=("mock", "wordpress"), default="mock")
    parser.add_argument("--llm-replay", metavar="FILE",
                        help="use the content of FILE as the LLM response instead of calling the LLM")
    parser.add_argument("--mock-fail-status", type=int, metavar="CODE",
                        help="mock destination only: answer every call with this HTTP status")
    parser.add_argument("--ledger", help="default: state/ledger_<destination>.json, so a mock run "
                                         "does not mark records as done for WordPress")
    parser.add_argument("--evidence-dir", default="evidence")
    args = parser.parse_args(argv)

    if args.source == "file":
        if not args.input or args.ids:
            parser.error("the file source needs --input FILE (and no --ids)")
        records = load_records(args.input)
        source_name = args.input
    else:
        if not args.ids or args.input:
            parser.error("the propstack source needs --ids (and no --input)")
        try:
            ids = read_ids(args.ids)
            records = load_propstack_records(ids)
        except PropstackError as e:
            print(f"Run stopped: {e}. Nothing was sent to the LLM or the destination.")
            return 2
        source_name = f"propstack ({len(ids)} unit ids)"
        print(f"Propstack: {len(records)} units read")
    if args.llm_replay:
        with open(args.llm_replay, encoding="utf-8") as f:
            replay = f.read()
        llm = lambda description, furnishing_text: replay
    else:
        llm = call_llm
    if args.destination == "wordpress":
        destination = WordPressDestination()
    else:
        destination = MockDestination(fail_status=args.mock_fail_status)

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]  # to the millisecond: one folder per run
    evidence_dir = os.path.join(args.evidence_dir, run_id)
    try:
        ledger_path = args.ledger or os.path.join("state", f"ledger_{args.destination}.json")
        run = run_flow(records, llm, destination, Ledger(ledger_path), evidence_dir)
    except LLMError as e:
        print(f"Run stopped: {e}. Nothing was written for the texts not yet processed.")
        return 2

    for r in run["results"]:
        line = f"{str(r['property_id']):>8}  {r['status']}"
        if r["reason"]:
            line += f"  [{r['reason']}]"
        if isinstance(r["detail"], dict):
            written = r["status"] in ("tagged", "tagged_with_review", "no_features")
            line += f"  tags {'written' if written else 'not written'}: {len(r['detail']['tags'])}"
            if r["detail"]["review"]:
                line += "  review: " + ", ".join(r["detail"]["review"])
            if r["detail"]["downgrades"]:
                line += "  downgraded: " + ", ".join(r["detail"]["downgrades"])
        print(line)
    counts = Counter(r["status"] for r in run["results"])
    writes = sum(1 for r in run["results"] if r["status"] in ("tagged", "tagged_with_review", "no_features"))
    summary = {"run_id": run_id, "input": source_name, "destination": args.destination,
               "llm": "replay" if args.llm_replay else "live",
               "model": None if args.llm_replay else model_name(),
               "records": len(records), "statuses": dict(counts), "llm_calls": run["llm_calls"],
               "llm_retries": run["llm_retries"], "destination_writes": writes,
               "unknown_input_keys": run["unknown_keys"],
               "results": [{k: r[k] for k in ("property_id", "status", "reason")} for r in run["results"]]}
    os.makedirs("logs", exist_ok=True)
    with open(os.path.join("logs", f"run_{run_id}.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"\n{len(records)} records: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
    model = "replay, no model" if args.llm_replay else f"model {model_name()}"
    print(f"LLM calls: {run['llm_calls']} (+{run['llm_retries']} retries, {model}), destination writes: {writes}")
    if run["unknown_keys"]:
        print("Ignored unknown input keys: " + ", ".join(run["unknown_keys"]))
    print(f"Evidence: {evidence_dir}   Run log: logs/run_{run_id}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
