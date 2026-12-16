"""Duplicate ledger: which property ID and text hash were already processed (contracts.md section 4)."""
import json
import os
from datetime import datetime, timezone

FINAL_STATUSES = ("tagged", "tagged_with_review", "no_features")


class Ledger:
    def __init__(self, path=None):
        """path=None keeps the ledger in memory only (used by the tests)."""
        self.path = path
        self.entries = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.entries = json.load(f)

    @staticmethod
    def _key(property_id, text_hash):
        return f"{property_id}:{text_hash}"

    def is_done(self, property_id, text_hash):
        """True only if the same ID and hash ended in a final status before."""
        entry = self.entries.get(self._key(property_id, text_hash))
        return bool(entry) and entry["status"] in FINAL_STATUSES

    def record(self, property_id, text_hash, status):
        """Only final statuses are kept, so every other record is processed again next run."""
        key = self._key(property_id, text_hash)
        if status in FINAL_STATUSES:
            # the listing now carries the tags of this text: forget any earlier text of the same
            # listing, so that a text changed back to an old version is processed again
            for old in [k for k in self.entries if k.startswith(f"{property_id}:") and k != key]:
                del self.entries[old]
            self.entries[key] = {"status": status,
                                 "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        else:
            self.entries.pop(key, None)
        self.save()

    def save(self):
        if not self.path:
            return
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.entries, f, indent=2)
