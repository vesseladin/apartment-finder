"""Reads property records from a JSON file. Does not validate: that is the next step."""
import json


def load_records(path):
    """The file holds one record (object) or a list of records. Returns a list."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else [data]
