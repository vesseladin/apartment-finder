"""The Propstack export converter, with an invented export row."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from convert_propstack_export import convert  # noqa: E402
from input_validation import validate_record  # noqa: E402

ROW = {
    "list": "B", "propstack_id": "1", "website_post_id": "90010", "project_id": "77",
    "project_name": "Example Court", "title": "Bright two-room flat",
    "description_text": "Helle Zweizimmerwohnung mit Parkett und offener Küche im dritten Obergeschoss.",
    "furnishing_text": "None", "ticked_features": "lift; cellar; duplicated",
    "marketing_type": "rent", "price_eur": "0", "base_rent_eur": 950, "total_rent_eur": 0,
    "living_space_m2": "58.4", "rooms": "2", "construction_year": "1998",
    "heating_type": "Fußbodenheizung", "floor": "3. OG", "number_of_floors": "None",
    "condition": "", "apartment_type": "Etagenwohnung",
}


def test_row_becomes_a_valid_record():
    record = convert(ROW)
    assert validate_record(record) == (True, [], [])
    assert record["id"] == 90010
    assert record["furnishing_text"] == ""
    assert (record["price"], record["price_label"]) == (950.0, "Kaltmiete")
    assert (record["rooms"], record["area_m2"]) == (2.0, 58.4)
    assert record["fields"] == {"Baujahr": "1998", "Etage": "3. OG",
                                "Heizungsart": "Fußbodenheizung", "Kategorie": "Etagenwohnung"}
    assert record["feature_fields"] == ["Personenaufzug", "Keller"]


def test_missing_title_and_id_are_caught_by_the_input_contract():
    record = convert({**ROW, "title": "None", "website_post_id": ""})
    ok, errors, _ = validate_record(record)
    assert not ok
    assert {(e["reason"], e["field"]) for e in errors} == {("missing_field", "id"), ("missing_field", "title")}
