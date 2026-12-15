"""Input contract checks, text normalisation and the text hash (contracts.md section 1)."""
import hashlib
import re

KNOWN_KEYS = {"id", "project", "title", "description", "furnishing_text", "price", "price_label",
              "rooms", "area_m2", "area_label", "fields", "feature_fields"}
MIN_DESCRIPTION_LENGTH = 50


def normalise(text):
    """Every run of whitespace becomes one space; the ends are trimmed."""
    return re.sub(r"\s+", " ", text or "").strip()


def text_hash(description, furnishing_text):
    joined = normalise(description) + "\n---\n" + normalise(furnishing_text)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_record(record):
    """Return (ok, errors, unknown_keys). Each error is {"reason": code, "field": name}."""
    errors = []

    def err(reason, field):
        errors.append({"reason": reason, "field": field})

    if not isinstance(record, dict):
        return False, [{"reason": "wrong_type", "field": "(record)"}], []

    unknown = sorted(k for k in record if k not in KNOWN_KEYS)

    # id
    if "id" not in record or record["id"] is None:
        err("missing_field", "id")
    elif not isinstance(record["id"], int) or isinstance(record["id"], bool) or record["id"] <= 0:
        err("wrong_type", "id")

    # required non-empty strings
    for field in ("project", "title"):
        value = record.get(field)
        if value is None:
            err("missing_field", field)
        elif not isinstance(value, str):
            err("wrong_type", field)
        elif not value.strip():
            err("missing_field", field)

    # description
    description = record.get("description")
    if description is None:
        err("missing_field", "description")
    elif not isinstance(description, str):
        err("wrong_type", "description")
    elif len(description.strip()) < MIN_DESCRIPTION_LENGTH:
        err("text_too_short", "description")

    # optional text
    if record.get("furnishing_text") is not None and not isinstance(record["furnishing_text"], str):
        err("wrong_type", "furnishing_text")

    # optional numbers: JSON numbers only
    for field, minimum_exclusive in (("price", None), ("rooms", 0), ("area_m2", 0)):
        value = record.get(field)
        if value is None:
            continue
        if not _is_number(value):
            err("wrong_type", field)
        elif minimum_exclusive is None and value < 0:
            err("wrong_type", field)
        elif minimum_exclusive is not None and value <= minimum_exclusive:
            err("wrong_type", field)

    # optional labels
    for field in ("price_label", "area_label"):
        if record.get(field) is not None and not isinstance(record[field], str):
            err("wrong_type", field)

    # pass-through structures
    fields = record.get("fields")
    if fields is not None and not (isinstance(fields, dict)
                                   and all(isinstance(k, str) and isinstance(v, str) for k, v in fields.items())):
        err("wrong_type", "fields")
    feature_fields = record.get("feature_fields")
    if feature_fields is not None and not (isinstance(feature_fields, list)
                                           and all(isinstance(v, str) for v in feature_fields)):
        err("wrong_type", "feature_fields")

    # most informative reason first: a missing field, then a wrong type, then a short text
    order = {"missing_field": 0, "wrong_type": 1, "text_too_short": 2}
    errors.sort(key=lambda e: order[e["reason"]])
    return not errors, errors, unknown
