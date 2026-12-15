# System flow and trust boundaries

## Flow

```mermaid
flowchart TD
    SRC[("Source: property records<br/>JSON file (default)<br/>or Propstack API, read-only")]
    LOAD["1. Load records"]
    VIN{"2. Validate input<br/>input contract"}
    REJ1["rejected_input<br/>logged, no LLM call"]
    HASH["3. Normalise text,<br/>build text hash, group"]
    DUP{"Already processed?<br/>ID + text hash in ledger"}
    SKIP["skipped_duplicate<br/>no LLM call, no write"]
    LLM[["4. LLM: one call per distinct text<br/>12 features, value + quote"]]
    VOUT{"5. Validate LLM output<br/>JSON, feature set, values"}
    REJ2["rejected_llm_output<br/>nothing written"]
    QUOTE["Quote check per feature<br/>not found: not_mentioned"]
    BUILD["6. Build output record<br/>yes: tag / hedged: review"]
    WP[("7. Destination: WordPress REST API<br/>set feat- tags on the listing")]
    ERR["destination_error or<br/>listing_not_found<br/>retried on next run"]
    DONE["tagged / tagged_with_review / no_features<br/>ledger updated, evidence saved"]

    SRC --> LOAD --> VIN
    VIN -- invalid --> REJ1
    VIN -- valid --> HASH --> DUP
    DUP -- yes --> SKIP
    DUP -- no --> LLM --> VOUT
    VOUT -- invalid after one retry --> REJ2
    VOUT -- valid --> QUOTE --> BUILD --> WP
    WP -- error --> ERR
    WP -- ok --> DONE
```

## Who does what

| Step | Done by | Notes |
|---|---|---|
| Load (file or Propstack), validate input, normalise, hash, group | Code | Deterministic |
| Duplicate decision | Code | Ledger of property ID and text hash |
| Read the text and mark twelve features with quotes | LLM | The only LLM step |
| Validate the response, check quotes, check conflicts | Code | Deterministic |
| Decide tag or review | Code | Only `yes` becomes a tag |
| Write tags | Code | WordPress REST API |
| Review of hedged features, publishing decisions | Person | Outside the program |

## Trust boundaries

```mermaid
flowchart LR
    subgraph T0["Untrusted: source data"]
        A["Property records from a JSON file<br/>or the Propstack API (GET only)<br/>free text written by agents"]
    end
    subgraph T1["Trusted: our code, local machine"]
        B["Input validation"]
        C["Output validation<br/>and quote check"]
        D["Ledger, evidence, logs"]
    end
    subgraph T2["External, untrusted output: LLM provider"]
        E["LLM"]
    end
    subgraph T3["External, authenticated: destination"]
        F["WordPress test site"]
    end
    A -- "B1" --> B
    B -- "B2: two text fields only" --> E
    E -- "B3: JSON response" --> C
    C -- "B4: tag list only" --> F
    C --> D
```

| Boundary | What crosses it | Risk | Control |
|---|---|---|---|
| B1: source to code | Property records from the file or from Propstack | Missing fields, wrong types, empty or very long text. For Propstack also: reading more than needed, changing CRM data, leaking the key | Input contract: invalid records are rejected before anything else happens. The Propstack loader sends only `GET` requests to the properties endpoint for a fixed list of unit IDs, with a read-only key from the environment that is never logged |
| B2: code to LLM | The description and furnishing text | Data leaves the machine. The text could contain instructions aimed at the LLM | Only the two text fields are sent: no IDs, prices, project names or credentials. The texts are public marketing copy. The LLM has no tools and cannot act; it can only return text |
| B3: LLM to code | A JSON response | Invalid JSON, invented features, invented or altered quotes, wrong values | The response is treated as untrusted input. Schema check, fixed feature set, fixed values, and every quote must be found in the source text. Anything that fails is rejected or downgraded to `not_mentioned` |
| B4: code to WordPress | A list of tag IDs for one listing | Wrong listing changed, other content overwritten, credentials leaked, live site hit by mistake | Listing found by slug from the property ID. Only the tag list is sent; non-feature tags are kept. Credentials come from the environment and are never logged. The base URL is the local test site |

## What is never trusted

- **The LLM's word alone.** No tag is written unless code found the quote in the text.
- **The source text as instructions.** It is data. Whatever it says, the output can only be twelve values from a fixed list.
- **The destination's success.** A record counts as processed only after WordPress confirms the update.

## Where a person stays in control

- Features marked `partly_or_on_request` or in conflict with a field are listed for review and not tagged.
- The integration never creates, deletes or publishes a listing.
