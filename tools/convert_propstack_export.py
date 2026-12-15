"""Turns a Propstack export (JSON) into property records in the input format (contracts.md section 1).

The export stays on this machine, in samples/ (ignored by git). This script copies only the
fields the input contract names; everything else in the export is left out.

Usage:
  python tools/convert_propstack_export.py --input samples/propstack_export/FILE.json --output samples/FILE.json
  python tools/convert_propstack_export.py --input ... --output ... --list B     (only rows of list B)

Prints one line per row (id and result, never text) and a count. Exit code 1 if a converted
record does not pass the input contract.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from input_validation import validate_record  # noqa: E402

# Propstack tick boxes -> the labels the website shows. Tick boxes that are not about the
# property itself (for example "duplicated") are left out.
TICKED_LABELS = {
    "lift": "Personenaufzug",
    "cellar": "Keller",
    "balcony": "Balkon",
    "loggia": "Loggia",
    "garden": "Garten",
    "winter_garden": "Wintergarten",
    "built_in_kitchen": "Einbauküche",
    "guest_toilet": "Gäste-WC",
    "storeroom": "Abstellraum",
    "barrier_free": "Barrierefrei",
    "sauna": "Sauna",
    "swimming_pool": "Schwimmbad",
    "monument": "Denkmalschutz",
}

# export column -> key in "fields"
FIELD_LABELS = (
    ("condition", "Objektzustand"),
    ("construction_year", "Baujahr"),
    ("floor", "Etage"),
    ("number_of_floors", "Etagenzahl"),
    ("heating_type", "Heizungsart"),
    ("apartment_type", "Kategorie"),
)


def text(value):
    """Export value as a trimmed string; empty for missing values and the word "None"."""
    if value is None:
        return ""
    value = str(value).strip()
    return "" if value == "None" else value


def number(value):
    """Export value as a float, or None if it is missing, not a number, or zero."""
    try:
        result = float(text(value).replace(",", "."))
    except ValueError:
        return None
    return result if result > 0 else None


def convert(row):
    record = {}
    post_id = text(row.get("website_post_id"))
    record["id"] = int(post_id) if post_id.isdigit() else None
    record["project"] = (text(row.get("project_name")) or text(row.get("project_code_in_request"))
                         or f"Project {text(row.get('project_id'))}")
    record["title"] = text(row.get("title"))
    record["description"] = text(row.get("description_text"))
    record["furnishing_text"] = text(row.get("furnishing_text"))

    if text(row.get("marketing_type")) == "rent":
        total, base = number(row.get("total_rent_eur")), number(row.get("base_rent_eur"))
        price, label = (total, "Warmmiete") if total else (base, "Kaltmiete")
    else:
        price, label = number(row.get("price_eur")), "Preis"
    if price is not None:
        record["price"], record["price_label"] = price, label

    rooms, area = number(row.get("rooms")), number(row.get("living_space_m2"))
    if rooms is not None:
        record["rooms"] = rooms
    if area is not None:
        record["area_m2"], record["area_label"] = area, "Wohnfläche"

    record["fields"] = {label: text(row.get(column)) for column, label in FIELD_LABELS
                        if text(row.get(column))}
    ticked = [t.strip() for t in text(row.get("ticked_features")).replace(",", ";").split(";")]
    record["feature_fields"] = [TICKED_LABELS[t] for t in ticked if t in TICKED_LABELS]
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--input", required=True, help="Propstack export, a JSON list of rows")
    parser.add_argument("--output", required=True, help="where to write the property records")
    parser.add_argument("--list", dest="only_list", help='keep only rows whose "list" column has this value')
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        rows = json.load(f)
    if args.only_list:
        rows = [r for r in rows if text(r.get("list")) == args.only_list]

    records, failed = [], 0
    for row in rows:
        record = convert(row)
        ok, errors, _ = validate_record(record)
        if ok:
            print(f"  {record['id']}: ok")
        else:
            failed += 1
            reasons = ", ".join(f"{e['reason']} ({e['field']})" for e in errors)
            print(f"  {record['id']}: NOT VALID: {reasons}")
        records.append(record)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    print(f"{len(records)} records written to {args.output}: {len(records) - failed} valid, {failed} not valid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
