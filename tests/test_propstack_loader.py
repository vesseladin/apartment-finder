"""The Propstack source. No test calls Propstack: the HTTP call is replaced by a fake."""
import json
import os
import urllib.error

import pytest

import app
import propstack_loader
from conftest import ROOT, load_example
from input_validation import validate_record
from propstack_loader import PropstackError, load_records, read_ids, unit_to_record


def test_unit_is_mapped_to_a_valid_record():
    record = unit_to_record(load_example("propstack_unit.json"))

    ok, errors, unknown = validate_record(record)
    assert ok, errors
    assert unknown == []
    assert record["id"] == 90002
    assert record["project"] == "project_Y"
    assert record["title"] == "Sanierte 2-Zimmer-Wohnung mit Loggia"
    assert (record["price"], record["price_label"]) == (1180.0, "Warmmiete")
    assert (record["rooms"], record["area_m2"]) == (2.0, 58.5)
    assert record["fields"] == {"Objektzustand": "Saniert", "Baujahr": "1912", "Etage": "3. OG"}
    assert record["feature_fields"] == ["Personenaufzug", "Keller"]


def test_long_note_is_the_fallback_and_loses_its_html():
    record = unit_to_record(load_example("propstack_unit.json"))

    assert "<" not in record["description"] and "&" not in record["description"]
    assert record["description"].startswith("Diese Wohnung im dritten Obergeschoss wurde vollständig saniert.")
    assert "In allen Wohnräumen liegt Eichenparkett.\nEin Stellplatz" in record["description"]
    assert record["furnishing_text"] == "Fußbodenheizung in allen Räumen\nGegensprechanlage mit Video"


def test_plain_values_without_wrappers_work_too():
    unit = {"id": 5, "title": "Wohnung am Park", "description_note": "x" * 60, "project_id": 3,
            "marketing_type": "BUY", "price": "350000", "rooms": 3}
    record = unit_to_record(unit)

    assert record["title"] == "Wohnung am Park"
    assert record["project"] == "Project 3"
    assert (record["price"], record["price_label"], record["rooms"]) == (350000.0, "Preis", 3.0)
    assert validate_record(record)[0]


def test_unit_without_text_is_left_to_the_input_contract():
    record = unit_to_record({"id": 6, "title": "Ohne Text"})

    ok, errors, _ = validate_record(record)
    assert not ok
    assert {e["field"] for e in errors} >= {"description"}


def test_read_ids_from_list_and_file(tmp_path):
    assert read_ids("101, 102,101") == [101, 102]
    path = tmp_path / "ids.txt"
    path.write_text("# units for the demo\n201\n\n202  # second\n", encoding="utf-8")
    assert read_ids(str(path)) == [201, 202]


@pytest.mark.parametrize("spec", ["", "12a", "1;2", ",".join(str(n) for n in range(1, 52))])
def test_read_ids_rejects_bad_input(spec):
    with pytest.raises(PropstackError):
        read_ids(spec)


def test_loader_fetches_exactly_the_given_units():
    calls = []

    def fake_get(url, api_key):
        calls.append((url, api_key))
        unit = load_example("propstack_unit.json")
        # the answer is in another order and holds a unit nobody asked for
        return {"data": [dict(unit, id=99), dict(unit, id=12), dict(unit, id=11)], "meta": {"total_count": 3}}

    records = load_records([11, 12], api_key="test-key", get=fake_get)

    assert [r["id"] for r in records] == [11, 12]
    assert calls == [("https://api.propstack.de/v1/units?property_ids=11,12&expand=1&archived=-1&per=2", "test-key")]


def test_a_unit_missing_from_the_answer_stops_the_run():
    unit = load_example("propstack_unit.json")

    with pytest.raises(PropstackError, match="did not return 1 of 2 units: 12"):
        load_records([11, 12], api_key="test-key", get=lambda url, api_key: [dict(unit, id=11)])


def test_request_is_a_get_with_the_key_in_the_header(monkeypatch):
    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"id": 1}'

    def fake_urlopen(request, timeout):
        seen["method"] = request.get_method()
        seen["url"] = request.full_url
        seen["key"] = request.get_header("X-api-key")
        return FakeResponse()

    monkeypatch.setattr(propstack_loader.urllib.request, "urlopen", fake_urlopen)
    propstack_loader.http_get("https://api.propstack.de/v1/units/1?new=1", "test-key")

    assert seen == {"method": "GET", "url": "https://api.propstack.de/v1/units/1?new=1", "key": "test-key"}


def test_missing_key_stops_before_any_call(monkeypatch):
    monkeypatch.delenv("PROPSTACK_API_KEY", raising=False)

    def never(url, api_key):
        raise AssertionError("no call expected")

    with pytest.raises(PropstackError, match="PROPSTACK_API_KEY is not set"):
        load_records([1], get=never)


@pytest.mark.parametrize("code, hint", [(401, "key not accepted"), (404, "address not found"), (503, "request failed")])
def test_http_error_stops_the_run_without_showing_the_key(code, hint):
    def failing_get(url, api_key):
        raise urllib.error.HTTPError(url, code, "error", None, None)

    with pytest.raises(PropstackError) as e:
        load_records([7], api_key="secret-test-key", get=failing_get)

    assert f"HTTP {code}" in str(e.value) and hint in str(e.value)
    assert "secret-test-key" not in str(e.value)


def test_whole_flow_from_the_propstack_source(monkeypatch, tmp_path, capsys):
    unit = load_example("propstack_unit.json")
    monkeypatch.setattr(app, "load_propstack_records", lambda ids: [unit_to_record(dict(unit, id=i)) for i in ids])
    response = {"features": [
        {"feature": key, "value": "not_mentioned", "quote": None, "source": None}
        for key in ("floor_to_ceiling_windows", "open_kitchen_living", "shared_outdoor_area", "altbau_charm",
                    "triple_glazing", "photovoltaics", "security", "level_access_shower")
    ] + [
        {"feature": "parquet", "value": "yes", "quote": "In allen Wohnräumen liegt Eichenparkett", "source": "description"},
        {"feature": "intercom", "value": "yes", "quote": "Gegensprechanlage mit Video", "source": "furnishing_text"},
        {"feature": "underfloor_heating", "value": "yes", "quote": "Fußbodenheizung in allen Räumen",
         "source": "furnishing_text"},
        {"feature": "parking_available", "value": "partly_or_on_request",
         "quote": "Ein Stellplatz kann auf Anfrage angemietet werden", "source": "description"},
    ]}
    replay = tmp_path / "response.json"
    replay.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    code = app.main(["--source", "propstack", "--ids", "31,32", "--destination", "mock",
                     "--llm-replay", str(replay), "--ledger", str(tmp_path / "ledger.json"),
                     "--evidence-dir", str(tmp_path / "evidence")])

    out = capsys.readouterr().out
    assert code == 0
    assert "Propstack: 2 units read" in out
    assert out.count("tagged_with_review") >= 2
    assert "LLM calls: 1 " in out  # both units share one text, so one call
    log = json.loads((tmp_path / "logs" / os.listdir(tmp_path / "logs")[0]).read_text(encoding="utf-8"))
    assert log["input"] == "propstack (2 unit ids)"


def test_source_and_arguments_must_match(capsys):
    with pytest.raises(SystemExit):
        app.main(["--source", "propstack", "--destination", "mock"])
    with pytest.raises(SystemExit):
        app.main(["--destination", "mock"])
    assert ROOT  # keeps the import used


def test_spaces_and_quotes_around_the_key_are_removed(monkeypatch):
    monkeypatch.setenv("PROPSTACK_API_KEY", ' "test-key" ')
    seen = []
    load_records([1], get=lambda url, api_key: seen.append(api_key) or [{"id": 1}])

    assert seen == ["test-key"]
