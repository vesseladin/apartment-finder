"""LLM contract checks, quote check, conflict check and the output record (contracts.md 2.2 and 3)."""
import json
import re

from features import HEDGE_PATTERN, KEYS, SOURCES, VALUES, field_hints, tag_slug
from input_validation import normalise

MAX_QUOTE_LENGTH = 300


def parse_llm_json(raw):
    """Return the parsed object, or None if the response is not one JSON object."""
    try:
        data = json.loads((raw or "").strip())
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def validate_llm_response(data, description, furnishing_text):
    """Check a parsed LLM response against the LLM contract.

    Returns {"ok", "reason", "features", "downgrades"}. A response that breaks the feature set or
    the allowed values is rejected as a whole. A bad quote only downgrades that one feature.
    """
    rejected = lambda reason: {"ok": False, "reason": reason, "features": [], "downgrades": []}

    items = data.get("features") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        return rejected("wrong_feature_set")
    names = [i.get("feature") for i in items]
    # a name that is not a string (a list, an object) must be rejected, not crash the run
    if len(names) != len(KEYS) or not all(isinstance(n, str) for n in names) or set(names) != set(KEYS):
        return rejected("wrong_feature_set")
    if any(i.get("value") not in VALUES for i in items):
        return rejected("invalid_value")

    texts = {"description": normalise(description), "furnishing_text": normalise(furnishing_text)}
    by_name = {i["feature"]: i for i in items}
    features, downgrades = [], []
    for key in KEYS:  # fixed order, whatever order the LLM used
        item = by_name[key]
        value, quote, source = item["value"], item.get("quote"), item.get("source")
        if value == "not_mentioned":
            features.append({"feature": key, "value": value, "quote": None, "source": None})
            continue
        problem = None
        if (not isinstance(quote, str) or not normalise(quote) or len(quote) > MAX_QUOTE_LENGTH
                or source not in SOURCES):
            problem = "missing_quote"
        elif normalise(quote) not in texts[source]:
            problem = "quote_not_found"
        if problem:
            downgrades.append({"feature": key, "reason": problem, "claimed_value": value,
                               "quote": quote if isinstance(quote, str) else None, "source": source})
            features.append({"feature": key, "value": "not_mentioned", "quote": None, "source": None})
        else:
            if value == "yes" and re.search(HEDGE_PATTERN, normalise(quote).lower()):
                # a restriction always wins: the quote itself hedges, so no tag
                downgrades.append({"feature": key, "reason": "hedged_quote", "claimed_value": "yes",
                                   "quote": quote, "source": source})
                value = "partly_or_on_request"
            features.append({"feature": key, "value": value, "quote": quote, "source": source})
    return {"ok": True, "reason": None, "features": features, "downgrades": downgrades}


def field_conflicts(features, record):
    """Features the LLM marked "no" although the source system's fields say they exist."""
    haystack = [v.lower() for v in record.get("feature_fields") or []]
    for k, v in (record.get("fields") or {}).items():
        haystack.append(f"{k} {v}".lower())
    conflicts = []
    for f in features:
        if f["value"] == "no" and any(h in text for h in field_hints(f["feature"]) for text in haystack):
            conflicts.append(f["feature"])
    return conflicts


def build_output_record(record, text_hash, features):
    """Output contract. Only "yes" becomes a tag. Status is set later, after the destination call."""
    conflicts = set(field_conflicts(features, record))
    tags, review, evidence = [], [], []
    for f in features:
        if f["value"] == "not_mentioned":
            continue
        evidence.append(dict(f))
        if f["value"] == "yes":
            tags.append(tag_slug(f["feature"]))
        elif f["value"] == "partly_or_on_request":
            review.append({**f, "reason": "hedged_statement"})
        elif f["feature"] in conflicts:
            review.append({**f, "reason": "conflict_with_field"})
    return {
        "property_id": record["id"],
        "listing_slug": f"property-{record['id']}",
        "text_hash": text_hash,
        "tags_to_set": tags,
        "review": review,
        "evidence": evidence,
        "status": None,
    }


def success_status(output_record):
    if not output_record["tags_to_set"]:
        return "no_features"
    return "tagged_with_review" if output_record["review"] else "tagged"
