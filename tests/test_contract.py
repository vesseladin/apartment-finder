"""Contract tests: the examples, the documents and the code agree."""
import copy
import os
import re

from app import run_flow
from conftest import ROOT, FakeLLM, load_example
from destination_client import MockDestination
from features import KEYS, tag_slug
from input_validation import normalise, text_hash, validate_record
from llm_transform import build_messages
from output_validation import build_output_record, field_conflicts, validate_llm_response


def test_feature_keys_match_contracts_md():
    with open(os.path.join(ROOT, "contracts.md"), encoding="utf-8") as f:
        section = f.read().split("### 2.3 Feature list")[1].split("## 3.")[0]
    assert tuple(re.findall(r"^\| `([a-z_]+)` \|", section, flags=re.M)) == KEYS
    assert len(KEYS) == 12


def test_valid_example_passes_and_invalid_example_fails(valid_record, invalid_record):
    assert validate_record(valid_record)[0] is True
    assert validate_record(invalid_record)[0] is False


def test_unknown_keys_are_ignored_and_reported(valid_record):
    valid_record["internal_note"] = "x"
    ok, errors, unknown = validate_record(valid_record)
    assert ok and unknown == ["internal_note"]


def test_text_hash_ignores_whitespace_differences(valid_record):
    a = text_hash(valid_record["description"], valid_record["furnishing_text"])
    b = text_hash("  " + valid_record["description"].replace("\n\n", " \n "), valid_record["furnishing_text"] + "\n")
    assert a == b == load_example("output_record.json")["text_hash"]


def test_examples_produce_the_example_output_record(valid_record, good_response, ledger):
    expected = load_example("output_record.json")
    validation = validate_llm_response(good_response, valid_record["description"], valid_record["furnishing_text"])
    assert validation["ok"] and validation["downgrades"] == []
    record = build_output_record(valid_record, expected["text_hash"], validation["features"])
    out = run_flow([valid_record], FakeLLM(good_response), MockDestination(), ledger)
    record["status"] = out["results"][0]["status"]
    assert record == expected


def test_only_yes_becomes_a_tag(valid_record, good_response):
    validation = validate_llm_response(good_response, valid_record["description"], valid_record["furnishing_text"])
    record = build_output_record(valid_record, "h", validation["features"])
    yes = [tag_slug(f["feature"]) for f in validation["features"] if f["value"] == "yes"]
    assert record["tags_to_set"] == yes
    assert "feat-floor-to-ceiling-windows" not in record["tags_to_set"]  # "teils" goes to review
    assert {r["feature"] for r in record["review"]} == {"floor_to_ceiling_windows", "parking_available"}


def test_quote_check_ignores_line_breaks_but_not_changed_words(valid_record, good_response, changed):
    spaced = changed(good_response, "intercom", quote="Gegensprechanlage   mit\nVideofunktion")
    v = validate_llm_response(spaced, valid_record["description"], valid_record["furnishing_text"])
    assert v["downgrades"] == []
    reworded = changed(good_response, "intercom", quote="Gegensprechanlage mit Video")
    v = validate_llm_response(reworded, valid_record["description"], valid_record["furnishing_text"])
    assert v["downgrades"] == []  # still a word-for-word part of the text
    invented = changed(good_response, "intercom", quote="Video-Gegensprechanlage")
    v = validate_llm_response(invented, valid_record["description"], valid_record["furnishing_text"])
    assert [d["reason"] for d in v["downgrades"]] == ["quote_not_found"]


def test_yes_with_a_restricting_word_in_the_quote_goes_to_review(valid_record, good_response, changed):
    # the LLM wrongly says "yes" although its own quote says "teils" / "auf Anfrage"
    response = changed(good_response, "floor_to_ceiling_windows", value="yes")
    response = changed(response, "parking_available", value="yes")
    v = validate_llm_response(response, valid_record["description"], valid_record["furnishing_text"])
    assert [(d["feature"], d["reason"]) for d in v["downgrades"]] == [
        ("floor_to_ceiling_windows", "hedged_quote"), ("parking_available", "hedged_quote")]
    record = build_output_record(valid_record, "h", v["features"])
    assert "feat-floor-to-ceiling-windows" not in record["tags_to_set"]
    assert "feat-parking-available" not in record["tags_to_set"]
    assert {r["feature"] for r in record["review"]} == {"floor_to_ceiling_windows", "parking_available"}


def test_restricting_words_match_whole_words_only(valid_record, good_response, changed):
    valid_record["furnishing_text"] += ("\nFußbodenheizung ermöglicht behagliche Wärme"
                                        "\nParkett OPTIONAL\nStellplatz in der Garage oder im Carport")
    response = changed(good_response, "underfloor_heating", quote="Fußbodenheizung ermöglicht behagliche Wärme",
                       source="furnishing_text")
    v = validate_llm_response(response, valid_record["description"], valid_record["furnishing_text"])
    assert v["downgrades"] == []  # "ermöglicht" is not "möglich"
    response = changed(good_response, "parquet", quote="Parkett OPTIONAL", source="furnishing_text")
    v = validate_llm_response(response, valid_record["description"], valid_record["furnishing_text"])
    assert [d["reason"] for d in v["downgrades"]] == ["hedged_quote"]  # any capitalisation
    response = changed(good_response, "parking_available", value="yes",
                       quote="Stellplatz in der Garage oder im Carport", source="furnishing_text")
    v = validate_llm_response(response, valid_record["description"], valid_record["furnishing_text"])
    assert v["downgrades"] == []  # "oder" alone is left to the LLM, not to the code check


def test_quote_must_be_in_the_named_source(valid_record, good_response, changed):
    wrong_source = changed(good_response, "intercom", source="description")
    v = validate_llm_response(wrong_source, valid_record["description"], valid_record["furnishing_text"])
    assert [d["reason"] for d in v["downgrades"]] == ["quote_not_found"]


def test_no_that_conflicts_with_a_field_goes_to_review(valid_record, good_response, changed):
    valid_record["description"] += " Die Wohnung hat keine Gegensprechanlage."
    valid_record["feature_fields"].append("Gegensprechanlage")
    response = changed(good_response, "intercom", value="no", quote="keine Gegensprechanlage", source="description")
    v = validate_llm_response(response, valid_record["description"], valid_record["furnishing_text"])
    assert field_conflicts(v["features"], valid_record) == ["intercom"]
    record = build_output_record(valid_record, "h", v["features"])
    assert "feat-intercom" not in record["tags_to_set"]
    assert {"feature": "intercom", "reason": "conflict_with_field"}.items() <= \
        [r for r in record["review"] if r["feature"] == "intercom"][0].items()


def test_llm_receives_only_the_two_texts(valid_record):
    messages = build_messages(valid_record["description"], valid_record["furnishing_text"])
    sent = " ".join(m["content"] for m in messages)
    assert normalise(valid_record["description"]) in normalise(sent)
    for private in (str(valid_record["id"]), valid_record["project"], valid_record["title"], "489000", "Baujahr"):
        assert private not in sent
    for key in KEYS:
        assert key in sent


def test_same_text_for_two_properties_is_one_llm_call(valid_record, good_response, ledger):
    second = copy.deepcopy(valid_record)
    second["id"] = 90003
    llm, destination = FakeLLM(good_response), MockDestination()
    out = run_flow([valid_record, second], llm, destination, ledger)
    assert len(llm.calls) == 1 and out["llm_calls"] == 1 and len(destination.writes) == 2


def test_changed_text_is_processed_again(valid_record, good_response, ledger):
    run_flow([valid_record], FakeLLM(good_response), MockDestination(), ledger)
    valid_record["furnishing_text"] += "\nAbstellraum"
    llm = FakeLLM(good_response)
    out = run_flow([valid_record], llm, MockDestination(), ledger)
    assert out["results"][0]["status"] != "skipped_duplicate" and len(llm.calls) == 1


def test_missing_listing_and_existing_tags(valid_record, good_response, ledger):
    destination = MockDestination(listings={})
    out = run_flow([valid_record], FakeLLM(good_response), destination, ledger)
    assert out["results"][0]["status"] == "listing_not_found"
    destination = MockDestination(listings={"property-90001": ["altbau", "feat-photovoltaics"]})
    run_flow([valid_record], FakeLLM(good_response), destination, ledger)
    tags = destination.listings["property-90001"]
    assert "altbau" in tags and "feat-photovoltaics" not in tags and "feat-parquet" in tags


def test_every_record_gets_exactly_one_status(valid_record, invalid_record, good_response, ledger):
    out = run_flow([valid_record, invalid_record, copy.deepcopy(valid_record)],
                   FakeLLM(good_response), MockDestination(), ledger)
    assert [r["status"] for r in out["results"]] == ["tagged_with_review", "rejected_input", "skipped_duplicate"]
