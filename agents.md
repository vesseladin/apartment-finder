# agents.md

Instructions for any person or AI coding assistant working in this repository. Read this file and `contracts.md` before changing anything.

## Purpose

Turn the free-text description of a property listing into filter tags for a website's apartment finder. Many features buyers search for (underfloor heating, floor-to-ceiling windows, parking) are only mentioned in the description and have no database field, so they cannot be filtered. The integration reads each description, has an LLM mark which of twelve fixed features it mentions, checks every answer against the text, and sets the confirmed features as tags on the listing in WordPress.

## Active scope

One linear flow, one LLM call per distinct text:

1. Load property records from a JSON file (default) or, optionally, from the Propstack API with a read-only key.
2. Validate each record against the input contract.
3. Group records by text hash and skip those already processed.
4. One LLM transformation: text to twelve feature values with quotes.
5. Validate the LLM response against the LLM contract.
6. Build the output record.
7. Set the feature tags on the listing through the WordPress REST API.

## Contracts

`contracts.md` is the single source of truth for the input, LLM and output contracts, the feature definitions, the statuses and the six failure cases. If code and `contracts.md` disagree, the code is wrong. Change the contract first, then the code, in the same commit.

## Repository map

Files marked (Day 1) were written on Day 1. The code files were written on Day 2.

| Path | Content |
|---|---|
| `agents.md` (Day 1) | This file |
| `contracts.md` (Day 1) | The three contracts, feature definitions, failure cases |
| `scope.md` (Day 1) | Success criteria and scope limits |
| `flow.md` (Day 1) | System flow and trust boundaries |
| `README.md` (Day 1) | Purpose, setup, run instructions, file map |
| `examples/` (Day 1) | `input_valid.json`, `input_invalid.json`, `llm_response.json`, `output_record.json`. Invented texts only |
| `.env.example` (Day 1) | Variable names only |
| `app.py` | Entry point: runs the flow for a JSON file |
| `source_loader.py` | Reads the JSON file |
| `propstack_loader.py` | Optional: reads the named units from the Propstack API (GET only) and maps them to the input contract |
| `input_validation.py` | Input contract checks, text normalisation, text hash |
| `features.py` | The twelve feature keys, definitions and tag slugs |
| `llm_transform.py` | Prompt and the single LLM call |
| `output_validation.py` | LLM contract checks, quote check, conflict check |
| `destination_client.py` | WordPress REST client and a mock with the same interface |
| `ledger.py` | Duplicate ledger: property ID and text hash |
| `tests/`, `conftest.py` | Tests for each failure case, plus contract tests. They use a fake LLM and the mock destination |
| `tools/` | Helper scripts, not part of the flow: WordPress check, test-listing setup, failure-case evidence, Propstack export converter, comparison with the answer sheet |
| `examples/failure_evidence/` | Saved evidence for the six failure cases, made from the invented examples only |
| `requirements.txt` | `pytest` only. The application uses the Python standard library |
| `samples/` | Real listing records. Local only, ignored by git |
| `evidence/`, `logs/`, `state/` | Run output. Local only, ignored by git |

## Run and test commands

```
pytest
python app.py --input examples/input_valid.json --destination mock --llm-replay examples/llm_response.json
python app.py --input examples/input_valid.json --destination mock
python tools/make_failure_evidence.py
python tools/setup_wordpress_test_listings.py --input samples/property_records_local_only.json
python app.py --input samples/property_records_local_only.json --destination wordpress
```

- `--llm-replay FILE` uses the content of a file as the LLM response. No key and no account needed.
- Without `--llm-replay` the run calls the LLM and needs `OPENAI_API_KEY`. `OPENAI_MODEL` is optional.
- `--mock-fail-status 503` makes the mock destination fail, to show failure case 5.
- `tools/make_failure_evidence.py` runs the six failure cases with the invented examples and rewrites `examples/failure_evidence/`. No key needed.
- `tools/setup_wordpress_test_listings.py` creates empty draft listings named "Test listing <id>" on the local test site, so the WordPress run finds a listing for each record. It sends the id only.
- Processed records are remembered in `state/ledger_mock.json` or `state/ledger_wordpress.json`, one per destination. Delete that file to process everything again, also between two demo commands that use the same input.
- `python app.py --source propstack --ids samples/unit_ids_local_only.txt --destination mock` reads the named units from Propstack instead of a file. Needs `PROPSTACK_API_KEY`. The ids file stays in `samples/`.

## Definition of done

- A single command runs the whole flow on a JSON file.
- All success criteria in `scope.md` are met and measured.
- Each of the six failure cases in `contracts.md` has a passing test and saved evidence.
- A second run on unchanged input makes no LLM call and no WordPress write.
- No tag is written without a quote that code found in the source text.
- `README.md` lets someone else set up and run the project from a fresh clone.
- The repository contains no secrets and no original listing texts.

## Secrets rules

- Keys and passwords are read from environment variables at runtime: `OPENAI_API_KEY`, `OPENAI_MODEL`, `WP_BASE_URL`, `WP_USER`, `WP_APP_PASSWORD`, and for the optional source `PROPSTACK_API_KEY`.
- The Propstack key is a read-only key that belongs to the agency. It is used only on the project owner's machine and is never shared, pasted into a chat or tool, or stored in the repository.
- Never write a key or password into any file, log, test, example or commit message.
- Never print, log or inspect a secret, including its length or whether it is set. If a call fails with an authentication error, report the status code only.
- `.env` files are not used and are ignored by git. `.env.example` holds names only.

## Data rules

- `samples/`, `evidence/`, `logs/` and `state/` contain original listing texts and are never committed.
- Committed examples and test fixtures use invented or reworded texts. No agency name, project name or street address.
- The LLM receives the two text fields only. Never send IDs, prices, project names or credentials to the LLM.
- WordPress means the local test site. Never point `WP_BASE_URL` at a live website.
- Propstack is read only. The loader sends `GET` requests to the units endpoint and nothing else. No code in this repository may send `POST`, `PUT`, `PATCH` or `DELETE` to Propstack, or read contacts, deals, emails or documents.
- Tests never call Propstack. They use files in `examples/` or recorded, reworded responses.

## File-change rules

- Do not change `contracts.md` and code in separate commits when the change affects behaviour.
- Do not add a feature key, value or status without adding it to `contracts.md` first.
- Do not weaken a validation check to make a test pass. Fix the cause or record the case as a known limit in `scope.md`.
- Do not edit files in `samples/`. They are source data.
- Keep one responsibility per module, as in the repository map. No new top-level modules without updating the map.
- No authorship or tool-attribution lines in any file or commit.

## Out of scope

- Agents, tool calling, MCP servers, retrieval or vector search.
- More than one LLM transformation per text, or chained prompts.
- Syncing prices, availability, floor plans or media.
- Creating or deleting listings in WordPress as part of the flow. Only the two setup scripts in `tools/` create test listings, and only on the local test site.
- The apartment finder's user interface and search.
- Writing anything back to the CRM. Reading anything from it except properties.
- Extracting values such as parquet kind, completion date or distances.
- Location and neighbourhood features.
- Dashboards and notifications.
- Writing to any live production system. The only contact with one is the optional read-only Propstack source.
