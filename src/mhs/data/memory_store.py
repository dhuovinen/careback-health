"""An in-memory record store with the same interface as the SQLite Store (data/store.py).

Used by the demo walkthrough (ADR-064): a visitor's made-up records live here for the length of the tour and are
never written to a database, a file or a household's account.
"""

import copy
from datetime import datetime


class MemoryStore:
    def __init__(self):
        self._records: dict[tuple[str, str], dict] = {}
        self._edited: set[tuple[str, str]] = set()
        self._imports: list[dict] = []

    def all(self, kind: str) -> list[dict]:
        return [copy.deepcopy(r) for (k, i), r in sorted(self._records.items()) if k == kind]

    def get(self, kind: str, record_id: str) -> dict | None:
        found = self._records.get((kind, record_id))
        return copy.deepcopy(found) if found is not None else None

    def ids(self, kind: str) -> set[str]:
        return {i for k, i in self._records if k == kind}

    def upsert_many(self, items: list[tuple[str, dict]]) -> None:
        for kind, rec in items:
            self._records[(kind, rec["id"])] = copy.deepcopy(rec)

    def upsert(self, kind: str, record: dict, edited: bool = False) -> None:
        self.upsert_many([(kind, record)])
        if edited:
            self._edited.add((kind, record["id"]))

    def delete(self, kind: str, record_id: str, edited: bool = False) -> None:
        self._records.pop((kind, record_id), None)
        if edited:
            self._edited.add((kind, record_id))
        else:
            self._edited.discard((kind, record_id))

    def edited_ids(self, kind: str) -> set[str]:
        return {i for k, i in self._edited if k == kind}

    def clear_edited(self, items: list[tuple[str, str]]) -> None:
        self._edited.difference_update(items)

    def log_import(self, source: str, summary: dict) -> None:
        self._imports.insert(0, {"imported_at": datetime.now().isoformat(timespec="seconds"), "source": source,
                                 "summary": copy.deepcopy(summary)})

    def imports(self, limit: int = 20) -> list[dict]:
        return copy.deepcopy(self._imports[:limit])
