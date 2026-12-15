# Success criteria and scope limits

## Measurable success criteria

Measured on the local sample set (23 records, 20 distinct text pairs) unless stated otherwise. Targets are set on Day 1 and may be adjusted once, with a reason, after the first full run on Day 3.

### Reliability

| # | Criterion | Target | How it is measured |
|---|---|---|---|
| R1 | Every input record ends in exactly one status from `contracts.md` | 100% | Count of statuses in the run log equals count of input records |
| R2 | Tags written without a quote that code found in the source text | 0 | Every tag in the destination request has a matching entry in `evidence` whose quote passed the check |
| R3 | LLM calls per run | Equal to the number of distinct new text hashes | Counter in the run log |
| R4 | Second run on unchanged input | 0 LLM calls, 0 WordPress writes, all `skipped_duplicate` | Run log of the second run |
| R5 | The six failure cases | 6 of 6 have a passing test and saved evidence | `pytest` and `examples/failure_evidence/summary.md`, made by `tools/make_failure_evidence.py` |
| R6 | Fields other than tags changed on a listing | 0 | Listing title and content compared before and after a run |

### Quality of the transformation

Measured against a hand-made answer sheet: for each of the 20 distinct text pairs (description plus furnishing text) and each of the 12 features, the correct value, written before the first LLM run.

| # | Criterion | Target | Why |
|---|---|---|---|
| Q1 | Precision of `yes`: of all features the system tags, the share that the answer sheet also marks `yes` | At least 95% | A wrong tag misleads a buyer. This is the costly error |
| Q2 | Recall of `yes`: of all features the answer sheet marks `yes`, the share the system tags | At least 80% | A missed tag only leaves the listing where it is today |
| Q3 | Hedged statements tagged as `yes` | 0 | "teils", "je nach Einheit" and "auf Anfrage" must go to review |
| Q4 | Quotes rejected by the quote check | Reported, no target | Shows how often the LLM did not copy exactly |

With 20 texts these numbers show that the approach works. They are not an accuracy claim for other data.

### Delivery

- One command runs the flow from a fresh clone, with the mock destination, without any account.
- `README.md`, `agents.md`, `contracts.md` and the four example files are complete and match the code.

## Scope limits

### In scope

- One source contract with two loaders: a JSON file of property records (default) and, optionally, the Propstack API with a read-only key.
- One LLM transformation: two text fields to twelve feature values with quotes.
- One destination: tags on existing listings in a local WordPress site, through the REST API, with a mock as fallback.
- Twelve features, four values, as defined in `contracts.md`.
- German listing texts.

### Out of scope

- Agents, tool calling, MCP, retrieval.
- Syncing any other listing data. Creating or deleting listings.
- The apartment finder's interface.
- Writing back to the CRM, or reading anything from it except properties.
- Value extraction (parquet kind, dates, distances) and neighbourhood features.
- Writing to any live production system.

### Known limits, stated openly

- **The program only knows what each text says.** A building with solar panels is not tagged if this flat's text does not mention them.
- **Silence is not "no".** A missing tag means "not confirmed by the text", not "the flat lacks the feature".
- **Small sample.** 20 distinct texts from one agency.
- **Review is manual.** Features marked `partly_or_on_request` are listed for a person; the project does not build a review screen.
- **Local test site.** The listings on the test site are created by a setup step and are not the agency's real listings.

## Optional source

The Propstack loader is an extension, not a requirement. The project is complete with the JSON file alone. All success criteria above are measured on the JSON file, so they do not depend on the live account. If the Propstack source is shown, it is shown with the mock destination or the local test site, never with a live website.

## Fallback

Writing tags through the WordPress REST API was verified on the local test site on Day 1. The mock destination remains for tests and for running the project without a WordPress site. It records the exact requests that would be sent.
