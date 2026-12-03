"""How well the card reader (`ingest/card.py`) reads a corpus of cards with answers (ING-11, TC-ING-11-13).

Each card file holds the OCR text of its front and back and the expected values. A field scores when the reader's
value matches the answer after normalizing spacing and case; a field the card doesn't print is not scored. The
owner sets the target from this measurement (ADR-062); there is none in code yet.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from mhs.ingest.card import CardReading, read_card

FIELDS = ["kind", "insurer", "plan_type", "group_number", "member_number", "effective_date", "people", "copays",
          "rx_bin", "rx_pcn", "rx_group", "payer_id", "member_services_phone", "claims_address"]


def _norm(value) -> str:
    return re.sub(r"[\s,.]+", " ", str(value)).strip().lower()


def _phone(reading: CardReading, label: str) -> str | None:
    return next((c.phone for c in reading.contacts if c.label == label and c.phone), None)


def _address(reading: CardReading, label: str) -> str | None:
    return next((c.address for c in reading.contacts if c.label == label and c.address), None)


def found(reading: CardReading) -> dict:
    """The reader's answer for each scored field."""
    subscriber = next((p for p in reading.people if p.subscriber), reading.people[0] if reading.people else None)
    number = reading.value("member_number") or (
        subscriber.member_number.value if subscriber and subscriber.member_number else None)
    return {
        "kind": reading.kind, "insurer": reading.value("insurer"), "plan_type": reading.value("plan_type"),
        "group_number": reading.value("group_number"), "member_number": number,
        "effective_date": reading.value("effective_date"),
        "people": sorted(p.name for p in reading.people),
        "copays": {k: f.value for k, f in reading.copays.items()},
        "rx_bin": reading.value("rx_bin"), "rx_pcn": reading.value("rx_pcn"), "rx_group": reading.value("rx_group"),
        "payer_id": reading.value("payer_id"), "member_services_phone": _phone(reading, "Member services"),
        "claims_address": _address(reading, "Claims address"),
    }


@dataclass
class Score:
    right: int = 0
    total: int = 0
    misses: list[str] = field(default_factory=list)

    @property
    def rate(self) -> float:
        return self.right / self.total if self.total else 1.0


@dataclass
class Result:
    cards: int
    fields: dict[str, Score]

    @property
    def overall(self) -> float:
        right = sum(s.right for s in self.fields.values())
        total = sum(s.total for s in self.fields.values())
        return right / total if total else 1.0


def same(name: str, want, got) -> bool:
    if name == "people":
        return [_norm(x) for x in want] == [_norm(x) for x in got]
    if name == "copays":
        return want == got
    return got is not None and _norm(want) == _norm(got)


def evaluate(corpus: Path) -> Result:
    files = sorted(corpus.glob("card-*.json"))
    scores = {name: Score() for name in FIELDS}
    for path in files:
        case = json.loads(path.read_text())
        got = found(read_card(case["front"], case["back"]))
        for name in FIELDS:
            want = case["expect"].get(name)
            if want in (None, {}, []):
                continue  # not printed on this card
            s = scores[name]
            s.total += 1
            if same(name, want, got[name]):
                s.right += 1
            else:
                s.misses.append(f"{path.stem}: expected {want!r}, read {got[name]!r}")
    return Result(len(files), scores)
