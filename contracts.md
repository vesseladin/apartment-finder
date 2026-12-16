# Contracts

Three contracts define the integration: what comes in, what the LLM may return, and what goes out. Code enforces all three. Example files are in `examples/`.

Status: Day 2. The contracts are implemented in code and covered by tests (`pytest`). The WordPress destination calls in section 3.1 were verified on the local test site on 2026-12-14 with `tools/check_wordpress.py` (11 of 11 checks passed). The optional Propstack source was built on 2026-12-15 and run against the live API on 2026-12-16 (section 1.1).

## 1. Input contract: property record

One JSON object per property, in the shape below. Two sources can deliver it (section 1.1). Everything after the loader sees only this shape.

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | integer | yes | Greater than 0. Identifies the property |
| `project` | string | yes | Non-empty |
| `title` | string | yes | Non-empty |
| `description` | string | yes | At least 50 characters after trimming |
| `furnishing_text` | string | no | May be empty. Defaults to `""` |
| `price` | number or null | no | If present, a JSON number, 0 or greater |
| `price_label` | string or null | no | |
| `rooms` | number or null | no | If present, a JSON number greater than 0 |
| `area_m2` | number or null | no | If present, a JSON number greater than 0 |
| `area_label` | string or null | no | |
| `fields` | object | no | Keys and values are strings |
| `feature_fields` | array of strings | no | Features already ticked in the source system |

Rules:

- Numbers must be JSON numbers. A value such as `"ca. 85 qm"` is a type error.
- Unknown extra keys are ignored and logged once per run.
- A record that breaks a rule is rejected with status `rejected_input` and a reason code (`missing_field`, `wrong_type`, `text_too_short`). It is never sent to the LLM.

Valid example: `examples/input_valid.json`. Invalid example: `examples/input_invalid.json`.

### 1.1 Sources

| Source | Use | Status |
|---|---|---|
| JSON file | Default. Fixed test input, failure cases, repeatable demo | Available |
| Propstack API, read-only key | Optional. Shows the flow on live CRM data | Built 2026-12-15. Live run on 2026-12-16: 3 units read, 3 tagged (mock destination, then the local WordPress test site) |

Both loaders return records in the shape above. Neither validates: validation is the next step and treats both sources as untrusted.

**Propstack loader**

- Base address `https://api.propstack.de/v1`, key sent in the `X-API-KEY` header, read from the environment.
- Only `GET` requests, only the units endpoint: `GET /units?property_ids=<ids>`, one call per run, and only the named units are kept from the answer. The loader never calls contacts, deals, emails or documents, and never writes.
- The loader fetches a fixed list of unit IDs given on the command line or in a local file, at most 50 per run. It does not list or crawl the account.
- A failed call (401, 403, 5xx, timeout) stops the run with a clear message and the status code. Nothing is sent to the LLM or to WordPress.

Field mapping, Propstack to input contract:

| Propstack field | Contract field | Checked against the public documentation |
|---|---|---|
| `id` (the Propstack unit id) | `id` | Yes |
| `title` | `title` | Yes |
| `description_note`; if empty, `long_description_note` with its HTML removed | `description` | Yes |
| `price`, or for rent `total_rent`, else `base_rent` | `price`, with `price_label` set from `marketing_type` | Yes |
| `living_space` | `area_m2` | Yes |
| `number_of_rooms` | `rooms` | Yes |
| `construction_year`, `floor` | `fields` | Yes |
| `condition`, `heating_type`, `number_of_floors`, `apartment_type` | `fields` | No. Seen in an export, not in the documentation |
| `furnishing_note`; if empty, `long_furnishing_note` with its HTML removed | `furnishing_text` | Yes |
| `project.title`, else "Project <project_id>" | `project` | Partly. The documentation shows `project.title` in one example |
| Tick boxes such as `lift`, `cellar`, `balcony` when `true` | `feature_fields` | No. Not in the documentation; to confirm from a real response |

Some fields can arrive wrapped as `{"label": ..., "value": ...}`; the loader accepts both forms. If a mapped field is absent in a response, the loader leaves it out and the input contract decides whether the record is valid.

### Pass-through fields

`price`, `price_label`, `rooms`, `area_m2`, `area_label`, `fields` and `feature_fields` are validated for type only. They are never sent to the LLM and never written to the destination.

### Text key

Code builds one key per distinct text:

```
text_hash = sha256( normalise(description) + "\n---\n" + normalise(furnishing_text) )
```

`normalise` replaces every run of whitespace, including line breaks, with one space and trims the ends. Records with the same `text_hash` share one LLM call.

## 2. LLM contract

### What the LLM receives

- The fixed list of twelve features with their definitions (section 2.3).
- Two labelled texts: `description` and `furnishing_text`.
- Nothing else. No ID, price, area, project name or credentials.

### What the LLM must return

One JSON object, nothing before or after it:

```json
{
  "features": [
    {"feature": "parquet", "value": "yes", "quote": "In allen Wohnräumen liegt Eichenparkett", "source": "description"},
    {"feature": "photovoltaics", "value": "not_mentioned", "quote": null, "source": null}
  ]
}
```

| Field | Type | Rule |
|---|---|---|
| `features` | array | Exactly twelve items, one per feature key, no duplicates |
| `feature` | string | One of the twelve keys in section 2.3 |
| `value` | string | `yes`, `no`, `partly_or_on_request` or `not_mentioned` |
| `quote` | string or null | Required for `yes`, `no` and `partly_or_on_request`. Copied from the text without changes. At most 300 characters. `null` for `not_mentioned` |
| `source` | string or null | `description` or `furnishing_text`: the text the quote was copied from. `null` for `not_mentioned` |

Full example: `examples/llm_response.json`.

### 2.1 Meaning of the four values

| Value | Meaning |
|---|---|
| `yes` | The quote states the feature for this property without a restriction |
| `no` | The quote rules the feature out in words |
| `partly_or_on_request` | The quote restricts the feature: "teilweise", "teils", "je nach Einheit", "je nach Verfügbarkeit", "auf Anfrage", "optional", "möglich", or alternatives joined by "oder" |
| `not_mentioned` | Every other case. Silence is never `no` |

Further rules given to the LLM:

- Planned features ("wird ausgestattet", "entsteht", "wird neu gestaltet") count as `yes` if promised for the finished property.
- Only the property and its building count. Statements about the neighbourhood are ignored.
- A statement about this specific unit takes precedence over a general statement about the project. Example: the project paragraph says "teils bodentiefe Fenster", the unit's own list says "Bodentiefe Fenster": the value is `yes`.

Known limit: the listing title is not sent to the LLM. A feature named only in the title (for example "Gründerzeithaus" in a title, while the texts give only a build year) gets no tag. Titles are advertising lines and differ between listings that share one description, so sending them would weaken the duplicate handling.

### 2.2 Checks code runs on the LLM response

| Check | If it fails |
|---|---|
| Response parses as JSON | One retry. Then status `rejected_llm_output`, reason `invalid_json` |
| `features` has exactly the twelve keys, each once | `rejected_llm_output`, reason `wrong_feature_set` |
| Every `value` is one of the four allowed | `rejected_llm_output`, reason `invalid_value` |
| `yes`, `no`, `partly_or_on_request` have a `quote` of at most 300 characters and a valid `source` | That feature is set to `not_mentioned`, reason `missing_quote` logged |
| `normalise(quote)` is contained in `normalise(named source text)` | That feature is set to `not_mentioned`, reason `quote_not_found` logged |
| `value` is `yes` but the quote itself contains a restricting word: "teilweise", "teils", "je nach", "auf Anfrage", "optional" or "möglich" (whole words, any capitalisation) | That feature is set to `partly_or_on_request`, reason `hedged_quote` logged. It goes to review, no tag written |
| `value` is `no` but `feature_fields` or `fields` say the feature exists | That feature is sent to review, reason `conflict_with_field`. No tag written |

A rejected response writes nothing to the destination for any property that shares the text.

If the LLM call itself fails (authentication, network, rate limit), the run stops with the error type and status code. That is not a contract problem, so no status is written: the records not yet processed stay unprocessed and the next run takes them again.

The restricting-word check makes "a restriction always wins" a rule that code enforces. It is deliberately blunt: a restricting word anywhere in the quote sends the feature to review, even if it restricts something else. That can cost a tag but never produces a wrong one. "oder" is not in the list: it is often harmless ("Tiefgarage oder Außenstellplatz"), so whether an "oder" puts the feature in doubt is left to the LLM.

The conflict check compares a `no` with fixed words per feature (for example "gegensprechanlage" for `intercom`), listed in `features.py`, against `feature_fields` and `fields`.

### 2.3 Feature list

| Key | Counts | Does not count |
|---|---|---|
| `parquet` | Parquet or real-wood flooring of any kind (oak, herringbone, two-layer, restored floorboards) | Vinyl, laminate, tiles, "wood look" |
| `floor_to_ceiling_windows` | Windows from floor to ceiling ("bodentief", "raumhoch") or a panoramic glass front | "Große Fenster", "lichtdurchflutet", "hell" without a statement about window height |
| `open_kitchen_living` | Kitchen and living area form one open room ("offene Küche", "Wohnküche") | A fitted kitchen; a pantry kitchen in a one-room apartment; "Wohnen, Kochen und Entspannen" as a general phrase; "offene Wohnbereiche" or an open floor plan with no kitchen named |
| `shared_outdoor_area` | The building or project has a courtyard, garden, roof terrace or play area that is not described as private | Private balcony, loggia, terrace or garden; shared indoor rooms; public parks |
| `altbau_charm` | The text itself describes the property or its building as an old building with character: "Altbau", "Gründerzeit", "Jahrhundertwende", or a named old-building element such as stucco or original doors. If the text says this only about some units of a project, the value is `partly_or_on_request` | A build year alone; "saniert" alone; high ceilings with no statement that the building is old; a floor type (restored floorboards count under `parquet`) |
| `triple_glazing` | Triple-glazed windows ("dreifach verglast", "3-fach") | "Isolierverglasung" or "Schallschutzfenster" without "dreifach" |
| `photovoltaics` | The building has a photovoltaic or solar thermal system | An energy class or KfW standard alone; "sonnig" |
| `security` | A burglar-protection measure: resistance class (RC2, RC3), burglar-resistant doors or windows, alarm system, security concept | Central locking alone; concierge; "sichere Lage" |
| `level_access_shower` | A shower level with the floor ("bodengleiche", "bodentiefe", "ebenerdige" or "schwellenlose Dusche") | Rain shower; "barrierearm" or "barrierefrei" alone |
| `intercom` | Door intercom, with or without video | A doorbell; a concierge |
| `underfloor_heating` | Heating through the floor in at least one room | Floor cooling alone |
| `parking_available` | The building or project has a parking space, garage or underground garage. Available to buy or rent counts when the text names a garage or spaces belonging to the building; the tag does not mean a space is included in the price. "Stellplatz möglich" alone names nothing and is `partly_or_on_request`. Shown to visitors as "Stellplatz verfügbar" | Street parking; public car parks; car sharing; boat moorings |
Decision on parking (2026-12-15): "Stellplätze können erworben werden" counts as `yes`. The tag says that a space can be had with the flat, possibly at extra cost. It does not say the space is included in the price or still free today; whether a space is still free is live data, not something a description can state. Texts with a real restriction ("auf Anfrage", "je nach Verfügbarkeit", "optional") stay `partly_or_on_request`.

## 3. Output contract: destination record

One record per property, built by code from the validated LLM result. Example: `examples/output_record.json`.

| Field | Type | Rule |
|---|---|---|
| `property_id` | integer | Copied from the input |
| `listing_slug` | string | `property-{id}`. Identifies the listing in WordPress |
| `text_hash` | string | From section 1 |
| `tags_to_set` | array of strings | One tag slug per feature with value `yes`. Slug: `feat-` plus the key with hyphens, for example `feat-underfloor-heating` |
| `review` | array | Features with `partly_or_on_request` or `conflict_with_field`, each with `feature`, `value`, `quote`, `source`, `reason` |
| `evidence` | array | Every feature that is not `not_mentioned`, with `feature`, `value`, `quote`, `source` |
| `status` | string | See 3.2 |

Only `yes` creates a tag. `no`, `partly_or_on_request` and `not_mentioned` never do.

### 3.1 Destination call: WordPress REST API (verified 2026-12-14)

1. Find the listing: `GET /wp-json/wp/v2/posts?slug=property-{id}`. No result: status `listing_not_found`. The integration never creates listings.
2. Make sure each tag in `tags_to_set` exists: `GET /wp-json/wp/v2/tags?slug=...`, create with `POST /wp-json/wp/v2/tags` if missing.
3. Read the listing's current tags. Keep every tag whose slug does not start with `feat-`. Replace the `feat-` tags with `tags_to_set`.
4. Update: `POST /wp-json/wp/v2/posts/{post_id}` with the new tag list only. Title, content and all other fields are not sent.

Authentication: WordPress application password with the account's username, over HTTPS or on the local site, read from the environment. A wrong password returns 401.

Errors: 401, 403, 5xx or a timeout give status `destination_error`. The record is not marked as processed, so the next run tries again. No automatic retry within a run except once on timeout.

### 3.2 Statuses

| Status | Meaning |
|---|---|
| `tagged` | Tags written, nothing for review |
| `tagged_with_review` | Tags written, at least one feature needs review |
| `no_features` | Valid result, no `yes` features. Existing `feat-` tags removed |
| `skipped_duplicate` | Same `property_id` and `text_hash` already processed |
| `rejected_input` | Input contract broken |
| `rejected_llm_output` | LLM contract broken |
| `listing_not_found` | No listing with this slug in WordPress |
| `destination_error` | WordPress call failed |

## 4. Duplicates and updates

- **Key:** `property_id` plus `text_hash`, kept in a local ledger file.
- **Same ID, same hash, earlier status final** (`tagged`, `tagged_with_review`, `no_features`): `skipped_duplicate`. No LLM call, no WordPress call.
- **Same ID, different hash:** the text changed. Process again and replace the `feat-` tags. The ledger then keeps only the newest text of that listing, so a text that is changed back to an earlier version is processed again too.
- **Same hash, different IDs:** one LLM call, result applied to each ID.
- **Earlier status not final** (`destination_error`, `listing_not_found`, `rejected_llm_output`): process again.

## 5. The six failure cases

| # | Case | Trigger | Result |
|---|---|---|---|
| 1 | Missing required input | `description` missing or shorter than 50 characters | `rejected_input`, `missing_field` or `text_too_short`. No LLM call |
| 2 | Invalid input type | `area_m2` is `"ca. 85 qm"` | `rejected_input`, `wrong_type`. No LLM call |
| 3 | Invalid LLM JSON | Response does not parse, also after one retry | `rejected_llm_output`, `invalid_json`. Nothing written |
| 4 | Missing or invalid LLM field | Unknown feature key or value: response rejected. Quote missing or not in the text: that feature becomes `not_mentioned` | `rejected_llm_output`, or downgrade with a logged reason |
| 5 | Destination failure | WordPress returns 401 or 503 | `destination_error`. Record stays unprocessed for the next run |
| 6 | Duplicate source record | Same `property_id` and `text_hash` again | `skipped_duplicate`. No LLM call, no write |

## 6. Evidence

For each run, code saves per property: the validated input (without pass-through fields), the raw LLM response, the validation result with reasons, the destination request and response, and the final status. The `evidence/` folder is not committed, because it contains original listing texts.
