"""The twelve feature keys, their definitions and tag slugs.

Mirrors contracts.md section 2.3. If this file and contracts.md disagree, this file is wrong.
"""

VALUES = ("yes", "no", "partly_or_on_request", "not_mentioned")
SOURCES = ("description", "furnishing_text")
TAG_PREFIX = "feat-"

# A "yes" whose quote contains one of these becomes partly_or_on_request (contracts.md 2.2).
HEDGE_PATTERN = r"\b(teilweise|teils|je nach|auf anfrage|optional|möglich)\b"

# key: (label shown on the website, what counts, what does not count, words that mean
# "the source system already says this feature exists" for the conflict check)
FEATURES = {
    "parquet": (
        "Parkett",
        "Parquet or real-wood flooring of any kind (oak, herringbone, two-layer, restored floorboards)",
        'Vinyl, laminate, tiles, "wood look"',
        ("parkett",),
    ),
    "floor_to_ceiling_windows": (
        "Bodentiefe Fenster",
        'Windows from floor to ceiling ("bodentief", "raumhoch") or a panoramic glass front',
        '"Große Fenster", "lichtdurchflutet", "hell" without a statement about window height',
        ("bodentiefe fenster",),
    ),
    "open_kitchen_living": (
        "Offene Küche",
        'Kitchen and living area form one open room ("offene Küche", "Wohnküche")',
        'A fitted kitchen; a pantry kitchen in a one-room apartment; "Wohnen, Kochen und Entspannen" as a general phrase; '
        '"offene Wohnbereiche" or an open floor plan with no kitchen named',
        ("offene küche", "wohnküche"),
    ),
    "shared_outdoor_area": (
        "Gemeinschaftliche Außenfläche",
        "The building or project has a courtyard, garden, roof terrace or play area that is not described as private",
        "Private balcony, loggia, terrace or garden; shared indoor rooms; public parks",
        ("gemeinschaftsgarten", "gartenmitbenutzung", "gemeinschaftsterrasse"),
    ),
    "altbau_charm": (
        "Altbau-Charme",
        'The text itself describes the property or its building as an old building with character: "Altbau", '
        '"Gründerzeit", "Jahrhundertwende", or a named old-building element such as stucco or original doors. '
        "If the text says this only about some units of a project, the value is partly_or_on_request",
        'A build year alone; "saniert" alone; high ceilings with no statement that the building is old; '
        "a floor type (restored floorboards count under parquet)",
        ("altbau",),
    ),
    "triple_glazing": (
        "Dreifachverglasung",
        'Triple-glazed windows ("dreifach verglast", "3-fach")',
        '"Isolierverglasung" or "Schallschutzfenster" without "dreifach"',
        ("dreifachverglasung", "dreifach verglast"),
    ),
    "photovoltaics": (
        "Photovoltaik",
        "The building has a photovoltaic or solar thermal system",
        'An energy class or KfW standard alone; "sonnig"',
        ("photovoltaik", "solar"),
    ),
    "security": (
        "Einbruchschutz",
        "A burglar-protection measure: resistance class (RC2, RC3), burglar-resistant doors or windows, "
        "alarm system, security concept",
        'Central locking alone; concierge; "sichere Lage"',
        ("alarmanlage", "einbruch"),
    ),
    "level_access_shower": (
        "Bodengleiche Dusche",
        'A shower level with the floor ("bodengleiche", "bodentiefe", "ebenerdige" or "schwellenlose Dusche")',
        'Rain shower; "barrierearm" or "barrierefrei" alone',
        ("bodengleiche dusche", "bodentiefe dusche"),
    ),
    "intercom": (
        "Gegensprechanlage",
        "Door intercom, with or without video",
        "A doorbell; a concierge",
        ("gegensprechanlage",),
    ),
    "underfloor_heating": (
        "Fußbodenheizung",
        "Heating through the floor in at least one room",
        "Floor cooling alone",
        ("fußbodenheizung", "fussbodenheizung"),
    ),
    "parking_available": (
        "Stellplatz verfügbar",
        "The building or project has a parking space, garage or underground garage. Available to buy or rent counts "
        "when the text names a garage or spaces belonging to the building; the tag does not mean a space is included "
        'in the price. "Stellplatz möglich" alone names nothing and is partly_or_on_request',
        "Street parking; public car parks; car sharing; boat moorings",
        ("stellplatz", "garage", "carport"),
    ),
}

KEYS = tuple(FEATURES)


def tag_slug(key):
    return TAG_PREFIX + key.replace("_", "-")


def tag_label(slug):
    key = slug[len(TAG_PREFIX):].replace("-", "_")
    return FEATURES[key][0] if key in FEATURES else slug


def field_hints(key):
    return FEATURES[key][3]
