# Failure cases: saved evidence

Made by `python tools/make_failure_evidence.py`. It uses only the invented records in `examples/`, a prepared LLM response and the mock destination. No LLM call and no WordPress call is made.

Each folder holds the full record of that run: input, raw LLM response, validation result, output record and destination calls.

| Folder | What happens | Status | LLM calls | Destination writes | As expected |
|---|---|---|---|---|---|
| `case_1_missing_input` | Record without a description | `rejected_input [missing_field]` | 0 | 0 | yes |
| `case_2_invalid_input_type` | Area given as the text "ca. 85 qm" | `rejected_input [wrong_type]` | 0 | 0 | yes |
| `case_3_invalid_llm_json` | LLM answers twice with plain text, not JSON | `rejected_llm_output [invalid_json]` | 2 | 0 | yes |
| `case_4a_invalid_llm_value` | LLM uses the value "maybe", which is not allowed | `rejected_llm_output [invalid_value]` | 1 | 0 | yes |
| `case_4b_invented_quote` | LLM says yes with a quote that is not in the text | `tagged_with_review` | 1 | 1 | yes |
| `case_5a_destination_fails` | Destination answers HTTP 503 | `destination_error [HTTP 503]` | 1 | 0 | yes |
| `case_5b_next_run_after_failure` | Same record again, destination works | `tagged_with_review` | 1 | 1 | yes |
| `case_6a_first_run` | Record processed for the first time | `tagged_with_review` | 1 | 1 | yes |
| `case_6b_same_record_again` | Same record and same text in a second run | `skipped_duplicate` | 0 | 0 | yes |

Notes:

- Case 3: two LLM calls, the first try and the one allowed retry.
- Case 4b: only the feature with the invented quote loses its tag (reason `quote_not_found`). The other features keep theirs.
- Case 5: after the failure nothing is marked as done, so the next run processes the record again.
- Case 6: the second run makes no LLM call and no write.
