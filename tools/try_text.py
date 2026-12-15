"""Try one sentence: what does the LLM say, and what does the code let through?

For demos. The sentence is used as the furnishing text of an invented listing with a neutral
description. The whole flow runs on it with the mock destination: nothing is written to
WordPress, nothing is saved, and the listing is not remembered as processed.

Usage:
  python tools/try_text.py "Stellplatz in der Tiefgarage, Parkett in allen Räumen"
  python tools/try_text.py "..." --llm-replay FILE      (a saved LLM response instead of a live call)

A live call needs OPENAI_API_KEY in the environment.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import run_flow  # noqa: E402
from destination_client import MockDestination  # noqa: E402
from features import FEATURES  # noqa: E402
from ledger import Ledger  # noqa: E402
from llm_transform import LLMError, call_llm, model_name  # noqa: E402
from output_validation import parse_llm_json  # noqa: E402

NEUTRAL_DESCRIPTION = "Wohnung in einem Mehrfamilienhaus. Alle weiteren Angaben stehen im Ausstattungstext."
SHORT = {"yes": "yes", "no": "no", "partly_or_on_request": "partly / on request", "not_mentioned": "not mentioned"}


def both(key):
    """German label as shown on the website, with the English feature name."""
    return f"{FEATURES[key][0]} ({key.replace('_', ' ')})"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("text", help="one or more sentences about a flat, in quotation marks")
    parser.add_argument("--llm-replay", metavar="FILE", help="use the content of FILE as the LLM response")
    args = parser.parse_args()

    record = {"id": 99999, "project": "Demo", "title": "Demo listing",
              "description": NEUTRAL_DESCRIPTION, "furnishing_text": args.text}
    raw_responses = []
    if args.llm_replay:
        with open(args.llm_replay, encoding="utf-8") as f:
            replay = f.read()
        source = lambda description, furnishing_text: replay
    else:
        source = call_llm

    def llm(description, furnishing_text):
        raw = source(description, furnishing_text)
        raw_responses.append(raw)
        return raw

    destination = MockDestination()
    try:
        run = run_flow([record], llm, destination, Ledger())
    except LLMError as e:
        print(f"Stopped: {e}.")
        return 2
    result = run["results"][0]

    print(f'\nText: "{args.text}"')
    print("LLM: " + ("saved response" if args.llm_replay else model_name()) + "\n")

    if result["status"] in ("rejected_input", "rejected_llm_output"):
        print(f"Result: {result['status']} [{result['reason']}]. Nothing would be written.")
        return 0

    claimed = {f.get("feature"): f for f in (parse_llm_json(raw_responses[-1]) or {}).get("features", [])
               if isinstance(f, dict)}
    downgraded = dict(d.split(" (") for d in result["detail"]["downgrades"])
    tags = set(result["detail"]["tags"])
    print("What the LLM said (features it did not find are left out):")
    shown = 0
    for key in FEATURES:
        claim = claimed.get(key, {})
        value = claim.get("value")
        if value in (None, "not_mentioned"):
            continue
        shown += 1
        print(f"  {both(key)}: {SHORT.get(value, value)}")
        print(f'      quote: "{claim.get("quote")}"')
        if key in downgraded:
            print(f"      CODE CHECK: not accepted ({downgraded[key].rstrip(')')})")
    if not shown:
        print("  nothing found")

    labels = [both(k) for k in FEATURES if "feat-" + k.replace("_", "-") in tags]
    review = [r.split(" (")[0] for r in result["detail"]["review"]]
    print("\nWhat the code would write to WordPress:")
    print("  tags: " + (", ".join(labels) if labels else "none"))
    if review:
        print("  for a person to review, no tag: " + ", ".join(both(k) for k in review))
    print(f"  status: {result['status']}   (mock destination, nothing was written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
