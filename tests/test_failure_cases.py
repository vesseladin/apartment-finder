"""One test per failure case in contracts.md section 5."""
import copy

from app import run_flow
from conftest import FakeLLM
from destination_client import MockDestination


def run(records, llm, destination, ledger):
    return run_flow(records, llm, destination, ledger)


# 1. Missing required input
def test_case_1_missing_description_is_rejected_without_llm_call(valid_record, good_response, ledger):
    del valid_record["description"]
    llm, destination = FakeLLM(good_response), MockDestination()
    result = run([valid_record], llm, destination, ledger)["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_input", "missing_field")
    assert llm.calls == [] and destination.writes == []


def test_case_1_short_description_is_rejected_without_llm_call(valid_record, good_response, ledger):
    valid_record["description"] = "Schöne Wohnung."
    llm, destination = FakeLLM(good_response), MockDestination()
    result = run([valid_record], llm, destination, ledger)["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_input", "text_too_short")
    assert llm.calls == [] and destination.writes == []


# 2. Invalid input type
def test_case_2_area_as_text_is_rejected_without_llm_call(valid_record, good_response, ledger):
    valid_record["area_m2"] = "ca. 85 qm"
    llm, destination = FakeLLM(good_response), MockDestination()
    result = run([valid_record], llm, destination, ledger)["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_input", "wrong_type")
    assert llm.calls == [] and destination.writes == []


def test_case_2_invalid_example_file_is_rejected(invalid_record, good_response, ledger):
    llm = FakeLLM(good_response)
    result = run([invalid_record], llm, MockDestination(), ledger)["results"][0]
    assert result["status"] == "rejected_input"
    assert {e["reason"] for e in result["detail"]} == {"wrong_type", "text_too_short"}
    assert llm.calls == []


# 3. Invalid LLM JSON
def test_case_3_invalid_json_is_retried_once_then_rejected(valid_record, ledger):
    llm, destination = FakeLLM("Here are the features: parquet yes"), MockDestination()
    out = run([valid_record], llm, destination, ledger)
    result = out["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_llm_output", "invalid_json")
    assert len(llm.calls) == 2 and out["llm_retries"] == 1
    assert destination.writes == []


def test_case_3_retry_that_returns_json_is_accepted(valid_record, good_response, ledger):
    llm = FakeLLM("not json", good_response)
    result = run([valid_record], llm, MockDestination(), ledger)["results"][0]
    assert result["status"] == "tagged_with_review"
    assert len(llm.calls) == 2


# 4. Missing or invalid LLM field
def test_case_4_unknown_feature_key_rejects_the_response(valid_record, good_response, ledger):
    good_response["features"][0]["feature"] = "sauna"
    destination = MockDestination()
    result = run([valid_record], FakeLLM(good_response), destination, ledger)["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_llm_output", "wrong_feature_set")
    assert destination.writes == []


def test_case_4_missing_feature_rejects_the_response(valid_record, good_response, ledger):
    good_response["features"].pop()
    result = run([valid_record], FakeLLM(good_response), MockDestination(), ledger)["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_llm_output", "wrong_feature_set")


def test_case_4_unknown_value_rejects_the_response(valid_record, good_response, changed, ledger):
    response = changed(good_response, "parquet", value="probably")
    destination = MockDestination()
    result = run([valid_record], FakeLLM(response), destination, ledger)["results"][0]
    assert (result["status"], result["reason"]) == ("rejected_llm_output", "invalid_value")
    assert destination.writes == []


def test_case_4_missing_quote_downgrades_only_that_feature(valid_record, good_response, changed, ledger):
    response = changed(good_response, "parquet", quote=None)
    destination = MockDestination()
    result = run([valid_record], FakeLLM(response), destination, ledger)["results"][0]
    assert result["status"] == "tagged_with_review"
    assert "feat-parquet" not in result["detail"]["tags"]
    assert "feat-intercom" in result["detail"]["tags"]
    assert result["detail"]["downgrades"] == ["parquet (missing_quote)"]


def test_case_4_invented_quote_downgrades_only_that_feature(valid_record, good_response, changed, ledger):
    response = changed(good_response, "photovoltaics", value="yes",
                       quote="Auf dem Dach befindet sich eine Photovoltaikanlage", source="description")
    result = run([valid_record], FakeLLM(response), MockDestination(), ledger)["results"][0]
    assert "feat-photovoltaics" not in result["detail"]["tags"]
    assert result["detail"]["downgrades"] == ["photovoltaics (quote_not_found)"]


# 5. Destination failure
def test_case_5_destination_error_leaves_record_unprocessed(valid_record, good_response, ledger):
    for status in (401, 503):
        failing = MockDestination(fail_status=status)
        result = run([copy.deepcopy(valid_record)], FakeLLM(good_response), failing, ledger)["results"][0]
        assert (result["status"], result["reason"]) == ("destination_error", f"HTTP {status}")
        assert failing.writes == []
    # the next run tries again and succeeds
    working = MockDestination()
    result = run([valid_record], FakeLLM(good_response), working, ledger)["results"][0]
    assert result["status"] == "tagged_with_review" and len(working.writes) == 1


# 6. Duplicate source record
def test_case_6_second_run_makes_no_llm_call_and_no_write(valid_record, good_response, ledger):
    run([valid_record], FakeLLM(good_response), MockDestination(), ledger)
    llm, destination = FakeLLM(good_response), MockDestination()
    out = run([valid_record], llm, destination, ledger)
    assert out["results"][0]["status"] == "skipped_duplicate"
    assert llm.calls == [] and destination.writes == [] and out["llm_calls"] == 0


def test_case_6_same_record_twice_in_one_file(valid_record, good_response, ledger):
    llm, destination = FakeLLM(good_response), MockDestination()
    out = run([valid_record, copy.deepcopy(valid_record)], llm, destination, ledger)
    assert [r["status"] for r in out["results"]] == ["tagged_with_review", "skipped_duplicate"]
    assert len(llm.calls) == 1 and len(destination.writes) == 1


def test_feature_name_that_is_not_text_is_rejected_not_a_crash(good_response):
    from output_validation import validate_llm_response
    for bad in (["parquet"], {"name": "parquet"}, 7, None):
        response = {"features": [dict(item) for item in good_response["features"]]}
        response["features"][0]["feature"] = bad
        result = validate_llm_response(response, "x" * 60, "")
        assert (result["ok"], result["reason"]) == (False, "wrong_feature_set")


def test_text_changed_and_changed_back_is_processed_again():
    from ledger import Ledger
    ledger = Ledger()
    ledger.record(1, "hash-a", "tagged")
    ledger.record(1, "hash-b", "tagged")       # the text changed: the listing now has the tags of B
    ledger.record(2, "hash-a", "tagged")       # another listing with text A is not affected

    assert not ledger.is_done(1, "hash-a")     # back to A: must be processed again
    assert ledger.is_done(1, "hash-b")
    assert ledger.is_done(2, "hash-a")
    ledger.record(1, "hash-a", "tagged")
    assert ledger.is_done(1, "hash-a") and not ledger.is_done(1, "hash-b")
