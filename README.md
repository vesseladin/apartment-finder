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
5. `examples/`: one valid and one invalid input, an LLM response, and the resulting output record.

## Status

Day 1 complete: use case, systems, contracts, `agents.md`, success criteria, flow and trust boundaries. The WordPress destination calls are verified on a local test site (`tools/check_wordpress.py`, 11 of 11 checks).

Day 2: the flow is built and runs end to end with the mock destination. 53 tests pass (state of 2026-12-16), covering the six failure cases and the contracts. Saved evidence for the six cases is in `examples/failure_evidence/summary.md`. The optional Propstack source was added on 2026-12-15 (see "Setup and run").

First measurement against the hand-made answer sheet (23 records, 20 distinct texts, mock destination, 2026-12-14, model `gpt-4o`, fourth run):

| Criterion | Result | Target |
|---|---|---|
| Q1 precision of `yes` | 97.9% (46 of 47 tags) | at least 95% |
| Q2 recall of `yes` | 88.5% (46 of 52) | at least 80% |
| Q3 hedged statements tagged as `yes` | 0 | 0 |
| Q4 quotes rejected by the quote check | 1 | reported |

After this run the word "oder" was taken out of the restricting-word check in code (2026-12-15), because it removed two correct parking tags. Replaying the saved LLM answers of the same run through the changed check, with no new LLM call, gives 98.0% precision (48 of 49) and 92.3% recall (48 of 52), with the same single wrong tag.

Run against the local WordPress site (2026-12-15, model `gpt-4o`, fifth run, the first real run with the changed check): 23 neutral test listings were created with `tools/setup_wordpress_test_listings.py`, then all 23 records were processed with 20 LLM calls and 23 writes (11 `tagged`, 7 `tagged_with_review`, 5 `no_features`).

| Criterion | Result | Target |
|---|---|---|
| Q1 precision of `yes` | 98.0% (49 of 50 tags) | at least 95% |
| Q2 recall of `yes` | 94.2% (49 of 52) | at least 80% |
| Q3 hedged statements tagged as `yes` | 0 | 0 |
| Q4 quotes rejected by the quote check | 0 | reported |

The one wrong tag is the same as before: old-building charm taken from a year of construction alone. A second run on the same input right after gave 23 `skipped_duplicate`, 0 LLM calls and 0 writes.

The result in the destination system: the 23 test listings in the WordPress admin with the tags this run wrote, shown with their display names.

![Test listings 1 to 12 with their tags in WordPress](examples/destination_evidence/wordpress_tags_1.png)

![Test listings 13 to 23 with their tags in WordPress](examples/destination_evidence/wordpress_tags_2.png)

How to read this: the prompt was revised three times after looking at errors on these same 20 texts, and the first run with the default small model reached 80.4% precision. The numbers show that the approach works on this sample. They are not an accuracy claim for other texts. A single run is also not a stability claim: the same model answered one parking sentence differently in two runs.

Test on unseen texts (2026-12-15, model `gpt-4o`, same prompt and code, no change after looking at the result): 18 further listings came from a Propstack export, converted with `tools/convert_propstack_export.py`. They belong to 13 projects, none of them in the first set, and none of their texts was used while the prompt was revised. The answer sheet for them was written before the run. One record has no title in the export and was rejected by the input contract (`rejected_input`, `missing_field`), with no LLM call and no write; the other 17 were processed with 17 LLM calls and 17 writes to the local WordPress site (9 `tagged`, 1 `tagged_with_review`, 7 `no_features`).

| Criterion | Result | Target |
|---|---|---|
| Q1 precision of `yes` | 100.0% (16 of 16 tags) | at least 95% |
| Q2 recall of `yes` | 80.0% (16 of 20) | at least 80% |
| Q3 hedged statements tagged as `yes` | 0 | 0 |
| Q4 quotes rejected by the quote check | 1 | reported |

No wrong tag. Four tags were missed: a courtyard and a wooden floor the LLM did not report, a garage it marked as partly, and an open kitchen where it gave the right quote but named the wrong text field, so the quote check rejected it. Recall is exactly at the target, with 20 `yes` values in the sheet, so one more miss would have put it below. These texts contain no restricted statement, so Q3 was not really tested here.

The same 17 unseen texts on the small model (2026-12-15, `gpt-4o-mini`, the default; mock destination, same prompt and code): the same totals as the larger model, 100.0% precision (16 of 16 tags) and 80.0% recall (16 of 20), Q3 0, no wrong tag. The four misses are different ones. Three are features the small model found but did not quote word for word (a changed capital letter twice, a changed word ending once), so the quote check removed them (Q4 = 3). The fourth is a solar system it marked as partly. It found the courtyard, the wooden floor, the garage and the open kitchen that the larger model missed. One run per model on 17 texts does not show which model is better; it shows the small model is not clearly worse here, and that its weak point is exact quoting.

Repeat run for stability (2026-12-15, `gpt-4o`, the same 17 unseen texts, mock destination, about 80 minutes after the first run): the same 16 tags on the same listings, the same feature sent to review, the same rejected quote, and the same scores. Of the 204 answers (17 texts, 12 features), 202 are identical; the two that differ switch between `no` and `not_mentioned` for old-building charm on two new buildings, which affects no tag. This is two runs on one day, not a guarantee: on the first set, one parking sentence was answered differently in two runs.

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
