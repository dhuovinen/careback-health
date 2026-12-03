"""Write the held-out insurance card corpus (ING-11, TC-ING-11-13): made-up cards in the varied layouts real cards
use, each with the answers, for `tools/card_accuracy.py`.

    uv run tools/make_card_corpus.py            # writes tests/card-corpus/card-NN.json

Every name, number and address is invented. The layouts are written from how cards vary (label spellings, where
the ID sits, date formats, copay wording, a table of members or a list), not from the reader's rules, so the
score is a fair measure; don't tune `ingest/card.py` against these cards. Deterministic (seeded), so the files only
change when this script does.
"""

import json
import random
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "tests" / "card-corpus"
COUNT = 40
SEED = 1162026

# (printed name, the name the reader should give: the reference list's canonical name, or as printed if unknown)
INSURERS = [
    ("Aetna", "Aetna"), ("Cigna Healthcare", "Cigna"), ("UnitedHealthcare", "UnitedHealthcare"),
    ("Blue Cross Blue Shield", "Blue Cross Blue Shield"), ("Humana", "Humana"), ("Anthem Blue Cross", "Anthem"),
    ("Kaiser Permanente", "Kaiser Permanente"), ("Oscar Health", "Oscar Health"), ("Premera Blue Cross", "Premera"),
    ("Harvard Pilgrim", "Harvard Pilgrim"), ("Lakeshore Health Plan", "Lakeshore Health Plan"),
    ("Northfield Mutual Health", "Northfield Mutual Health"), ("Cedar Valley Health", "Cedar Valley Health"),
]
DENTAL = [("Delta Dental", "Delta Dental"), ("MetLife", "MetLife"), ("Guardian", "Guardian"),
          ("Bayview Dental Plan", "Bayview Dental Plan")]
FIRST = ["Pat", "Jordan", "Alex", "Riley", "Morgan", "Casey", "Taylor", "Jamie", "Drew", "Quinn", "Avery", "Robin"]
LAST = ["Sample", "Tester", "Example", "Placeholder", "Fakename", "Mockley", "Dummond", "Specimen"]
PLAN_TYPES = ["PPO", "HMO", "EPO", "POS", "HDHP"]
PLAN_NAMES = {"PPO": ["Choice Plus PPO", "Open Access PPO", "Preferred PPO"], "HMO": ["Select HMO", "Value HMO"],
              "EPO": ["Connect EPO", "Essential EPO"], "POS": ["Open Access Plus POS", "Choice POS"],
              "HDHP": ["Saver HDHP", "HSA Advantage HDHP", "Bronze HDHP"]}
CITIES = [("Springfield", "IL", "62701"), ("Madison", "WI", "53703"), ("Dallas", "TX", "75201"),
          ("Salt Lake City", "UT", "84130"), ("Columbus", "OH", "43215"), ("Hartford", "CT", "06103")]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

ID_LABELS = ["Member ID:", "ID:", "ID #", "Member ID #", "Identification No.", "Subscriber ID:", "Member ID Number:"]
GROUP_LABELS = ["Group:", "Group #", "GRP:", "Group No.", "Group Number:", "Grp #"]
NAME_LABELS = ["Member:", "Name:", "Member Name:", "Subscriber:"]
COPAY_WORDS = {
    "primary_care": ["PCP", "Office Visit", "Primary Care", "PCP Visit"],
    "specialist": ["Specialist", "Spec", "Specialist Visit", "SPC"],
    "urgent_care": ["Urgent Care", "UC", "Urgent"],
    "emergency": ["ER", "Emergency Room", "Emergency", "ER Visit"],
}
MEMBER_SERVICE_LABELS = ["Member Services:", "Customer Service:", "Member Services", "Questions? Call",
                         "Customer Care:", "For Members:"]
CLAIMS_LABELS = ["Claims:", "Send claims to:", "Submit claims to:", "Mail claims to:", "Medical Claims:"]
PAYER_LABELS = ["Payer ID:", "Payer ID", "EDI Payer ID:", "Payor ID:", "Electronic Payer ID:"]
FILLER = ["This card does not guarantee coverage.", "Present this card at each visit.",
          "Possession of this card does not guarantee eligibility.", "In an emergency, call 911."]


def phone(rng: random.Random) -> tuple[str, str]:
    n = f"800555{rng.randint(1000, 9999)}"
    style = rng.choice(["1-{a}-{b}-{c}", "({a}) {b}-{c}", "{a}-{b}-{c}", "1 ({a}) {b}-{c}", "{a}.{b}.{c}"])
    return style.format(a=n[:3], b=n[3:6], c=n[6:]), f"{n[:3]}-{n[3:6]}-{n[6:]}"


def date_text(rng: random.Random, year: int, month: int) -> tuple[str, str]:
    iso = f"{year}-{month:02d}-01"
    style = rng.randrange(5)
    text = [f"{month:02d}/01/{year}", f"{month}/1/{year}", f"{month:02d}/01/{str(year)[2:]}", iso,
            f"{MONTHS[month - 1]} 1, {year}"][style]
    label = rng.choice(["Eff. Date:", "Effective:", "Effective Date", "Coverage Start:", "Eff Date:"])
    return f"{label} {text}", iso


def member_id(rng: random.Random) -> str:
    letters = "".join(rng.choice("ABCDEFGHJKMNPRSTUVWXYZ") for _ in range(rng.choice([0, 1, 3])))
    return letters + "".join(rng.choice("0123456789") for _ in range(rng.choice([8, 9, 10, 11])))


def card(rng: random.Random, i: int) -> dict:
    dental = i % 8 == 7
    printed, insurer = rng.choice(DENTAL if dental else INSURERS)
    last = rng.choice(LAST)
    people = [f"{rng.choice(FIRST)} {last}"]
    for _ in range(rng.choice([0, 1, 2, 2, 3])):
        name = f"{rng.choice(FIRST)} {last}"
        if name not in people:
            people.append(name)
    upper = rng.random() < 0.7
    shown = [p.upper() if upper else p for p in people]
    base_id = member_id(rng)
    per_person = len(people) > 1 and rng.random() < 0.4
    numbers = {p: (f"{base_id}-{n:02d}" if per_person else base_id) for n, p in enumerate(people, 1)}
    group = "".join(rng.choice("0123456789") for _ in range(rng.choice([5, 6, 7, 8])))
    year, month = rng.choice([2026, 2026, 2027]), rng.choice([1, 1, 1, 7])
    eff_line, eff_iso = date_text(rng, year, month)
    plan_type = None if dental else rng.choice(PLAN_TYPES)
    plan_name = "Dental PPO" if dental else rng.choice(PLAN_NAMES[plan_type])
    front = [printed, plan_name]
    if per_person:
        front.append(rng.choice(["Name              ID Number", "Member Name       ID", "Members"]))
        front += [f"{n:<18}{numbers[p]}" for n, p in zip(shown, people)]
        front.append(f"{rng.choice(GROUP_LABELS)} {group}")
    else:
        style = rng.randrange(3)
        name_label, id_label, group_label = rng.choice(NAME_LABELS), rng.choice(ID_LABELS), rng.choice(GROUP_LABELS)
        if style == 0:
            front.append(f"{name_label} {shown[0]}   {id_label} {base_id}")
            front.append(f"{group_label} {group}")
        elif style == 1:
            front += [f"{name_label} {shown[0]}", f"{id_label} {base_id}", f"{group_label} {group}"]
        else:
            front += [shown[0], id_label.rstrip(":#. "), base_id, f"{group_label} {group}"]
        if len(people) > 1:
            front.append(rng.choice(["Dependents:", "Dependent(s):", "Covered Members:"]) + " " + ", ".join(shown[1:]))
    front.append(eff_line)
    copays: dict[str, int] = {}
    if not dental:
        parts = []
        for key in rng.sample(list(COPAY_WORDS), rng.randint(2, 4)):
            dollars = {"primary_care": [0, 20, 25, 30, 35], "specialist": [40, 50, 60, 75],
                       "urgent_care": [50, 75, 100], "emergency": [150, 250, 350, 500]}[key]
            amount = rng.choice(dollars)
            copays[key] = amount * 100
            word = rng.choice(COPAY_WORDS[key])
            parts.append(f"{word}{rng.choice([' ', ': ', ' - '])}${amount}")
        sep = rng.choice(["   ", "\n"])
        front += sep.join(parts).split("\n")
    rx: dict[str, str] = {}
    if not dental and rng.random() < 0.85:
        rx = {"bin": rng.choice(["610014", "003858", "004336", "610502"]),
              "pcn": rng.choice(["MEDADV", "A4", "ADV", "CN", "9999"]),
              "group": "RX" + "".join(rng.choice("0123456789") for _ in range(4))}
        b, p, g = (rng.choice(["RxBIN", "BIN:", "Rx BIN", "BIN"]), rng.choice(["RxPCN", "PCN:", "Rx PCN", "PCN"]),
                   rng.choice(["RxGrp", "RxGroup", "Rx Group:", "RXGRP"]))
        if rng.random() < 0.5:
            front.append(f"{b} {rx['bin']}   {p} {rx['pcn']}   {g} {rx['group']}")
        else:
            front += [f"{b} {rx['bin']}", f"{p} {rx['pcn']}", f"{g} {rx['group']}"]
    if rng.random() < 0.3:
        front.append(rng.choice(FILLER))

    back: list[str] = []
    expect_back: dict = {}
    if rng.random() < 0.9:
        ms_text, ms = phone(rng)
        label = rng.choice(MEMBER_SERVICE_LABELS)
        if rng.random() < 0.3:
            back += [label.rstrip(":"), ms_text]
        else:
            back.append(f"{label} {ms_text}")
        expect_back["member_services_phone"] = ms
        for extra in rng.sample(["Provider Services:", "Pharmacy Help Desk:", "24/7 Nurse Line:",
                                 "Prior Authorization:"], rng.randint(0, 3)):
            back.append(f"{extra} {phone(rng)[0]}")
        city, state, zipc = rng.choice(CITIES)
        box = f"PO Box {rng.randint(1000, 99999)}"
        who = f"{printed} Claims" if rng.random() < 0.5 else printed
        style = rng.randrange(3)
        claims_label = rng.choice(CLAIMS_LABELS)
        if style == 0:
            back.append(f"{claims_label} {who}, {box}, {city}, {state} {zipc}")
            address = f"{who}, {box}, {city}, {state} {zipc}"
        elif style == 1:
            back += [claims_label, who, box, f"{city}, {state} {zipc}"]
            address = f"{who}, {box}, {city}, {state} {zipc}"
        else:
            back += [f"{claims_label} {box}", f"{city}, {state} {zipc}"]
            address = f"{box}, {city}, {state} {zipc}"
        expect_back["claims_address"] = address
        payer = "".join(rng.choice("0123456789") for _ in range(5))
        back.append(f"{rng.choice(PAYER_LABELS)} {payer}")
        expect_back["payer_id"] = payer
        if rng.random() < 0.6:
            back.append(f"www.{printed.lower().replace(' ', '')}.example")
        if rng.random() < 0.3:
            back.append(rng.choice(FILLER))

    subscriber = people[0]
    expect = {
        "kind": "dental" if dental else "medical",
        "insurer": insurer,
        "plan_type": plan_type,
        "group_number": group,
        "member_number": numbers[subscriber],
        "effective_date": eff_iso,
        "people": sorted(people),
        "copays": copays,
        "rx_bin": rx.get("bin"), "rx_pcn": rx.get("pcn"), "rx_group": rx.get("group"),
        **{k: expect_back.get(k) for k in ("payer_id", "member_services_phone", "claims_address")},
    }
    return {"front": "\n".join(front) + "\n", "back": ("\n".join(back) + "\n") if back else "", "expect": expect}


def main() -> None:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("card-*.json"):
        old.unlink()
    for i in range(COUNT):
        (OUT / f"card-{i:02d}.json").write_text(json.dumps(card(rng, i), indent=2) + "\n")
    print(f"wrote {COUNT} cards to {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
