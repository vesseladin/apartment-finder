# Apartment finder features

Course project: Project 1, System Contracts and AI Integration.

**Slides, in the browser:**

- [The presentation](https://vesseladin.github.io/apartment-finder/presentation/slides.html): eight slides with six screen recordings. Arrow keys to move, click a video to play it full window, Esc to return.
- [The project in two minutes](https://vesseladin.github.io/apartment-finder/presentation/two_minutes.html): one slide with use case, problem, who would invest, and the end-to-end flow.

## Purpose

A property website's apartment finder can only filter on features that exist as database fields. Many features buyers look for, such as underfloor heating, floor-to-ceiling windows or a parking space, are only mentioned in the free-text description. This integration reads each description, has an LLM mark which of twelve fixed features it mentions, checks every answer against the text, and sets the confirmed features as filter tags on the listing in WordPress.

| | |
|---|---|
| Source | Property records as a JSON file (default). Optional second source: the Propstack CRM API with a read-only key |
| LLM transformation | Two text fields to twelve feature values, each with a quote as evidence |
| Destination | WordPress REST API on a local test site: tags on the listing. Mock as fallback |

## Start here

1. `agents.md`: purpose, scope, rules for working in this repository.
2. `contracts.md`: input, LLM and output contracts, feature definitions, the six failure cases.
3. `flow.md`: system flow and trust boundaries.
4. `scope.md`: measurable success criteria, scope limits, known limits.
5. `results.md`: every measurement in detail, with the misses and how to read the numbers.
6. `examples/`: one valid and one invalid input, an LLM response, and the resulting output record.

## Status

Finished and presented on 2026-12-17. The flow runs end to end from a JSON file or, read only, from the Propstack CRM, through the LLM step and the checks in code, to tags on listings in a local WordPress test site. 53 tests pass, covering the six failure cases and the contracts. Saved evidence for the six cases is in `examples/failure_evidence/summary.md`.

Results against hand-made answer sheets:

| Criterion | Target | 20 tuning texts, `gpt-4o` | 17 unseen texts, `gpt-4o` | 17 unseen texts, `gpt-4o-mini` |
|---|---|---|---|---|
| Q1 tags that are right (precision of `yes`) | at least 95% | 98.0% (49 of 50) | 100.0% (16 of 16) | 100.0% (16 of 16) |
| Q2 features found (recall of `yes`) | at least 80% | 94.2% (49 of 52) | 80.0% (16 of 20) | 80.0% (16 of 20) |
| Q3 hedged statements tagged as `yes` | 0 | 0 | none in sample | none in sample |
| Q4 quotes rejected by the quote check | reported | 0 | 1 | 3 |

The prompt was revised on the tuning texts, so only the unseen columns say anything about new texts, and there recall is exactly at the target. Every run, the misses, the repeat run and how to read the numbers are in [results.md](results.md).

## Setup and run

Python 3.10 or newer. The application uses only the standard library; `pytest` is needed for the tests.

```
pip install -r requirements.txt
pytest
python app.py --input examples/input_valid.json --destination mock --llm-replay examples/llm_response.json
python app.py --input examples/input_valid.json --destination mock
```

The third command runs the whole flow without any account: it replays a saved LLM response and uses the mock destination. The fourth calls the LLM and needs `OPENAI_API_KEY` in the environment. Both use the same record and the same ledger, so delete `state/ledger_mock.json` between them; otherwise the fourth reports `skipped_duplicate`, which is the duplicate rule working, not an error.

Each run prints one status per record and saves evidence per record in `evidence/` and a run log in `logs/`, which also names the model used. Processed records are remembered in `state/ledger_mock.json` or `state/ledger_wordpress.json`; delete that file to process everything again.

Required environment variables are listed by name in `.env.example`. Values are set in the environment, never in a file.

Optional second source, the Propstack CRM (read only):

```
python app.py --source propstack --ids samples/unit_ids_local_only.txt --destination mock
```

`--ids` takes unit ids, comma-separated, or a text file with one id per line (at most 50 per run). The key is read from `PROPSTACK_API_KEY`. The loader sends one `GET` request for the named units and nothing else, maps the answer to the input format, and hands the records to the same input check as the file source. The record id is the Propstack unit id. Status: covered by tests with an invented response (`examples/propstack_unit.json`) and run against the live API on 2026-12-16: 3 units read and 3 tagged, first with the mock destination, then with the local WordPress test site (recording: `presentation/media/6_propstack_live.mp4`, ids and tags only). The two text fields arrive as expected; the field names for the tick boxes and the project name have not been checked against a real answer.

## File map

| Path | Content |
|---|---|
| `README.md` | This file |
| `agents.md` | Working rules, repository map, definition of done |
| `contracts.md` | The three contracts and the failure cases |
| `flow.md` | Flow diagram and trust boundaries |
| `scope.md` | Success criteria and scope limits |
| `results.md` | Every measurement in detail: runs, misses, repeat run, how to read the numbers |
| `examples/` | Example files with invented texts |
| `.env.example` | Environment variable names |
| `app.py` | Entry point and the flow |
| `source_loader.py`, `input_validation.py` | Load records, check the input contract, text hash |
| `propstack_loader.py` | Optional source: reads the named units from the Propstack API (GET only) and maps them to the input format |
| `features.py` | The twelve features, definitions and tag names |
| `llm_transform.py` | The prompt and the single LLM call |
| `output_validation.py` | Checks on the LLM response, quote check, output record |
| `destination_client.py` | WordPress client and mock destination |
| `ledger.py` | Duplicate ledger |
| `tests/`, `conftest.py` | Tests with a fake LLM and the mock destination |
| `examples/destination_evidence/` | Screenshots of the local WordPress site after the run: test listings with their tags |
| `tools/check_wordpress.py` | Checks that a local WordPress site supports the destination calls |
| `tools/setup_wordpress_test_listings.py` | Creates neutral draft listings ("Test listing <id>") on the local WordPress site for the records of an input file |
| `tools/make_failure_evidence.py` | Runs the six failure cases with the invented examples and saves the evidence in `examples/failure_evidence/` |
| `tools/convert_propstack_export.py` | Turns a Propstack export (kept local in `samples/`) into property records in the input format and checks each against the input contract |
| `tools/try_text.py` | Demo helper: runs one sentence through the flow with the mock destination and shows what the LLM said and what the code accepted |
| `presentation/slides.html` | Slides for the project presentation, opened in a browser |
| `index.html` | Start page of the published site (GitHub Pages): forwards to the presentation |
| `presentation/two_minutes.html` | One slide: use case, problem, who would invest, end-to-end flow |
| `presentation/media/` | Screen recordings used in the slides: the end-to-end run with an invented listing, one sentence tried live, three failure cases, and the Propstack run (ids and tags only) |
| `tools/compare_with_answer_sheet.py` | Compares one run with the hand-made answer sheet: precision, recall and every disagreement |
| `samples/` | Real listing records, local only, not in the repository |

## Data note

The example files use invented texts. Real listing records used for local testing are kept out of the repository.
