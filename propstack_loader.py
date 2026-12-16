"""Optional second source: reads units from the Propstack CRM API and returns property records.

Read only. This module sends GET requests to the units endpoint and nothing else: it never
writes to Propstack and never reads contacts, deals, emails or documents. It fetches exactly
the unit ids it is given and does not list or crawl the account.

The key is read from the environment variable PROPSTACK_API_KEY at runtime and sent in the
X-API-KEY header. It is never printed, logged or stored.

The loader does not validate. Like the file loader it returns records in the shape of
contracts.md section 1, and the input contract decides what is valid.
"""
import html
import json
import os
import re
import urllib.error
import urllib.request

BASE_URL = "https://api.propstack.de/v1"
MAX_UNITS = 50  # a guard against fetching a whole account by mistake
TIMEOUT_SECONDS = 30

# Propstack field -> key in "fields" (shown on the website, never sent to the LLM)
FIELD_LABELS = (
    ("condition", "Objektzustand"),
    ("construction_year", "Baujahr"),
    ("floor", "Etage"),
    ("number_of_floors", "Etagenzahl"),
    ("heating_type", "Heizungsart"),
    ("apartment_type", "Kategorie"),
)

# Propstack tick box -> the label the website shows
TICKED_LABELS = {
    "lift": "Personenaufzug",
    "cellar": "Keller",
    "balcony": "Balkon",
    "loggia": "Loggia",
    "garden": "Garten",
    "winter_garden": "Wintergarten",
    "built_in_kitchen": "Einbauküche",
    "guest_toilet": "Gäste-WC",
    "storeroom": "Abstellraum",
    "barrier_free": "Barrierefrei",
    "sauna": "Sauna",
    "swimming_pool": "Schwimmbad",
    "monument": "Denkmalschutz",
}


class PropstackError(Exception):
    """The source could not be read. The message never contains the key."""


def read_ids(spec):
    """Unit ids from a comma-separated list ("101,102") or from a text file with one id per line.

    Lines that are empty or start with # are skipped.
    """
    if os.path.isfile(spec):
        with open(spec, encoding="utf-8") as f:
            parts = [line.split("#")[0] for line in f]
    else:
        parts = spec.split(",")
    ids = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if not part.isdigit():
            raise PropstackError(f"not a unit id: {part!r} (ids are whole numbers)")
        if int(part) not in ids:
            ids.append(int(part))
    if not ids:
        raise PropstackError("no unit ids given")
    if len(ids) > MAX_UNITS:
        raise PropstackError(f"{len(ids)} unit ids given, at most {MAX_UNITS} per run")
    return ids


def http_get(url, api_key):
    """One GET request. Returns the parsed JSON body."""
    request = urllib.request.Request(url, method="GET",
                                     headers={"X-API-KEY": api_key, "Accept": "application/json",
                                              "User-Agent": "apartment-finder-loader"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def value(field):
    """Propstack can wrap some fields as {"label": ..., "value": ...}. Returns the plain value."""
    if isinstance(field, dict) and "value" in field:
        return field["value"]
    return field


def plain_text(field):
    """A text field as plain text: wrapper removed, HTML tags and entities resolved, ends trimmed."""
    text = value(field)
    if not isinstance(text, str):
        return ""
    if "<" in text:
        text = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h[1-6])\s*/?>", "\n", text)
        text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def number(field):
    """A numeric field as a float, or None if it is missing, not a number, or not positive."""
    raw = value(field)
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        result = float(str(raw).strip().replace(",", "."))
    except ValueError:
        return None
    return result if result > 0 else None


def first_text(unit, *names):
    """The first of the named text fields that is not empty."""
    for name in names:
        text = plain_text(unit.get(name))
        if text:
            return text
    return ""


def unit_to_record(unit):
    """Map one Propstack unit to the input format. Absent fields are left out or left empty."""
    record = {"id": value(unit.get("id"))}

    project = unit.get("project")
    project_name = plain_text(project.get("title") or project.get("name")) if isinstance(project, dict) else ""
    project_id = value(unit.get("project_id"))
    record["project"] = (project_name or plain_text(unit.get("project_name"))
                         or (f"Project {project_id}" if project_id else ""))
    record["title"] = plain_text(unit.get("title"))
    # the short note is what the listing shows; the long note is the fallback
    record["description"] = first_text(unit, "description_note", "long_description_note")
    record["furnishing_text"] = first_text(unit, "furnishing_note", "long_furnishing_note")

    if str(value(unit.get("marketing_type")) or "").upper() == "RENT":
        total, base = number(unit.get("total_rent")), number(unit.get("base_rent"))
        price, label = (total, "Warmmiete") if total else (base, "Kaltmiete")
    else:
        price, label = number(unit.get("price")), "Preis"
    if price is not None:
        record["price"], record["price_label"] = price, label

    rooms = number(unit.get("number_of_rooms"))
    if rooms is None:
        rooms = number(unit.get("rooms"))
    if rooms is not None:
        record["rooms"] = rooms
    area = number(unit.get("living_space"))
    if area is not None:
        record["area_m2"], record["area_label"] = area, "Wohnfläche"

    fields = {}
    for name, label in FIELD_LABELS:
        raw = value(unit.get(name))
        if raw not in (None, "") and not isinstance(raw, (dict, list)):
            fields[label] = str(raw).strip()
    record["fields"] = fields
    record["feature_fields"] = [label for name, label in TICKED_LABELS.items() if value(unit.get(name)) is True]
    return record


def load_records(ids, api_key=None, get=http_get, base_url=BASE_URL):
    """Fetch the given units, in order, and return them as property records.

    Any failed call stops the run: nothing has been sent to the LLM or the destination yet.
    """
    # a key pasted with spaces or quotes around it would be refused by Propstack
    api_key = (api_key or os.getenv("PROPSTACK_API_KEY") or "").strip().strip("\"'").strip()
    if not api_key:
        raise PropstackError("PROPSTACK_API_KEY is not set")
    ids = [int(unit_id) for unit_id in ids]
    # One call to the list address, limited to the named ids. The single-unit address
    # (/units/<id>) answers 401 for the read-only key, the list address accepts it.
    url = (f"{base_url}/units?property_ids={','.join(str(i) for i in ids)}"
           f"&expand=1&archived=-1&per={len(ids)}")
    try:
        answer = get(url, api_key)
    except urllib.error.HTTPError as e:
        hint = {401: "key not accepted", 403: "key not allowed to read units",
                404: "address not found", 429: "too many requests"}.get(e.code, "request failed")
        raise PropstackError(f"Propstack answered HTTP {e.code} ({hint})") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise PropstackError(f"Propstack could not be reached ({type(e).__name__})") from None
    except ValueError:
        raise PropstackError("Propstack did not answer with JSON") from None
    units = answer.get("data") if isinstance(answer, dict) else answer
    if not isinstance(units, list):
        raise PropstackError("unexpected answer from Propstack: not a list of units")
    # keep only the units that were asked for, whatever the answer contains
    by_id = {value(u.get("id")): u for u in units if isinstance(u, dict)}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise PropstackError(f"Propstack did not return {len(missing)} of {len(ids)} units: "
                             + ", ".join(str(i) for i in missing))
    return [unit_to_record(by_id[i]) for i in ids]
