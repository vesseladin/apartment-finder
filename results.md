# Results in detail

All measurements, in the order they were made. The summary table is in the [README](README.md); the criteria Q1 to Q4 and their targets are defined in [scope.md](scope.md).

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
