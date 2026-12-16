"""The demo walkthrough's made-up household and the documents it receives, one step at a time (ADR-064).

Every name, amount, member ID and claim number here is invented. Dates count back from the day the demo is
opened, so the waiting periods behave the same whenever someone takes the tour. Each step lists the mock
documents that arrive in it (as ingest-file records, the same shape `mhs-admin import` takes) and where to look
in the app afterwards. Nothing here is ever written to a household's account: the demo app keeps it in memory.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

MEMBER = "Riley Sample"
MEMBER_ID = "XMP-000-1234"  # made up; shown on the mock documents only
INSURER = "Example Health"

PROVIDERS = {
    "prov-maple": {"name": "Maple Street Family Medicine", "kind": "physician_practice", "network_status": "in_network"},
    "prov-north": {"name": "Northside Imaging", "kind": "imaging", "network_status": "in_network"},
    "prov-clear": {"name": "Clearview Dermatology", "kind": "physician_practice", "network_status": "in_network"},
    "prov-corner": {"name": "Corner Pharmacy", "kind": "retailer", "network_status": "not_applicable"},
}


@dataclass
class Look:
    href: str  # a page of the app, inside the demo
    label: str
    point: str  # what to notice there


@dataclass
class Step:
    slug: str
    title: str
    story: str  # what to do now, said to the visitor as the household's member
    records: dict = field(default_factory=dict)  # ingest-file sections that arrive with the step
    documents: list[dict] = field(default_factory=list)  # the mock paper: [{"id", "kind", "from", "title"}]
    looks: list[Look] = field(default_factory=list)
    arrival: str = ""  # what just came in: the step's opening line
    lesson: str = ""  # what CareBack does for the member here, in one or two sentences


def _plans(years: set[int]) -> list[dict]:
    return [{
        "id": f"plan-{y}", "plan_year": y, "insurer": INSURER, "coverage_order": "primary",
        "plan_name": "Example HDHP 1700", "coverage_start": f"{y}-01-01", "coverage_end": f"{y}-12-31",
        "hsa_eligible_plan": True, "member_ids": ["mem-riley"], "coinsurance_rate": 0.2,
        "limits": [
            {"type": "deductible", "network": "in_network", "level": "individual", "amount": 1700},
            {"type": "deductible", "network": "in_network", "level": "family", "amount": 3400},
            {"type": "out_of_pocket_max", "network": "in_network", "level": "individual", "amount": 5000},
            {"type": "out_of_pocket_max", "network": "in_network", "level": "family", "amount": 10000},
        ]} for y in sorted(years)]


def _provider(pid: str) -> dict:
    return {"id": pid, **PROVIDERS[pid]}


def story(today: date | None = None) -> list[Step]:
    """The walkthrough, with dates counted back from today."""
    today = today or date.today()
    # The clinic, MRI and pharmacy visits stay in one plan year (a payment is checked within its plan year): this
    # one if it has room for them, else last year. The skin check is always last week, to be awaiting its EOB.
    end = today if today.timetuple().tm_yday > 215 else date(today.year - 1, 12, 31)
    year = end.year

    def ago(days: int) -> str:
        return (end - timedelta(days=days)).isoformat()

    def plan_of(day: str) -> str:
        return f"plan-{day[:4]}"

    visit_a, visit_b, visit_mri, visit_shop = ago(200), ago(150), ago(80), ago(40)
    visit_skin = (today - timedelta(days=9)).isoformat()
    years = {int(d[:4]) for d in (visit_a, visit_b, visit_mri, visit_skin, visit_shop)}

    def visit(vid: str, day: str, pid: str, category: str, description: str) -> dict:
        return {"id": vid, "date": day, "provider_id": pid, "plan_id": plan_of(day), "member_id": "mem-riley",
                "category": category, "description": description}

    steps = [
        Step(
            "setup", "Meet your plan",
            "You're Riley Sample, on an Example Health plan with a $1,700 deductible and an HSA. Open the "
            "card and import it into CareBack: every bill from now on is checked against this plan.",
            arrival="Your insurance card came in the mail.",
            records={"members": [{"id": "mem-riley", "name": MEMBER, "relationship": "self"}],
                     "plans": _plans(years),
                     "accounts": [{"id": "acct-hsa", "name": "HSA", "type": "hsa"},
                                  {"id": "acct-visa", "name": "Personal Visa", "type": "credit_card"}]},
            documents=[{"id": "card", "kind": "card", "from": INSURER, "title": "Insurance card"}],
            looks=[Look(f"/coverage?year={year}", "Coverage", "The plan's deductible, out-of-pocket maximum and coinsurance, "
                                                 "which every later check is measured against.")],
            lesson="CareBack checks each bill against the plan you actually have, so it starts with the plan."),
        Step(
            "eob", "Your EOB arrived",
            "It's about your sick visit two weeks ago. Open it and import it into CareBack. It isn't a bill: "
            "it's the insurer's word on what you owe.",
            arrival="Your EOB from Example Health just arrived.",
            records={"providers": [_provider("prov-maple")],
                     "visits": [visit("v-sick", visit_a, "prov-maple", "provider_visit", "Office visit, sinus infection")],
                     "documents": [{
                         "id": "eob-sick", "type": "eob", "date": ago(186), "plan_id": plan_of(visit_a),
                         "provider_id": "prov-maple", "visit_id": "v-sick",
                         "claim_number": "XC0000101", "claim_status": "processed", "network_status": "in_network",
                         "billed": 250.0, "allowed": 140.0, "adjustment": 110.0, "insurer_paid": 0.0,
                         "deductible": 140.0, "copay": 0.0, "coinsurance": 0.0, "not_covered": 0.0,
                         "patient_responsibility": 140.0,
                         "lines": [{"service_date": visit_a, "description": "Office visit, established patient",
                                    "code": "99213", "billed": 250.0, "allowed": 140.0, "insurer_paid": 0.0,
                                    "patient_responsibility": 140.0}]}]},
            documents=[{"id": "eob-sick", "kind": "eob", "from": INSURER, "title": "Explanation of Benefits"}],
            looks=[Look("/visits/v-sick", "The sick visit", "The EOB's numbers are checked against each other, and "
                                                            "the visit waits for the clinic's bill.")],
            lesson="The EOB is the insurer's word on what you owe. CareBack keeps it beside the visit so the bill can "
                   "be checked against it."),
        Step(
            "bill-matches", "The clinic's bill is here",
            "Open it and import it. CareBack will check it against the EOB you just added.",
            arrival="Maple Street Family Medicine sent you a statement.",
            records={"documents": [{
                "id": "bill-maple-1", "type": "provider_bill", "date": ago(170), "due_date": ago(140),
                "provider_id": "prov-maple", "network_status_shown": "in_network", "balance_due": 140.0,
                "lines": [{"visit_id": "v-sick", "description": "Office visit",
                           "billed_charge": 250.0, "insurance_paid": 0.0, "adjustment": 110.0,
                           "patient_amount": 140.0, "patient_paid": 0.0}]}]},
            documents=[{"id": "bill-maple-1", "kind": "bill", "from": PROVIDERS["prov-maple"]["name"],
                        "title": "Patient statement"}],
            looks=[Look("/visits/v-sick", "The sick visit", "Bill and EOB side by side, every check passed, "
                                                            "$140.00 owed.")],
            lesson="When the three records line up, CareBack says so plainly and you can pay with confidence."),
        Step(
            "discrepancy", "Two more envelopes",
            "Open both and import them. Watch what the clinic asks for the follow-up visit.",
            arrival="An EOB for your follow-up visit and a new statement from the clinic arrived.",
            records={"visits": [visit("v-follow", visit_b, "prov-maple", "provider_visit", "Follow-up visit")],
                     "documents": [
                         {"id": "eob-follow", "type": "eob", "date": ago(136), "plan_id": plan_of(visit_b),
                          "provider_id": "prov-maple", "visit_id": "v-follow",
                          "claim_number": "XC0000102", "claim_status": "processed", "network_status": "in_network",
                          "billed": 180.0, "allowed": 100.0, "adjustment": 80.0, "insurer_paid": 0.0,
                          "deductible": 100.0, "copay": 0.0, "coinsurance": 0.0, "not_covered": 0.0,
                          "patient_responsibility": 100.0,
                          "lines": [{"service_date": visit_b, "description": "Office visit, established patient",
                                     "code": "99213", "billed": 180.0, "allowed": 100.0, "insurer_paid": 0.0,
                                     "patient_responsibility": 100.0}]},
                         {"id": "bill-maple-2", "type": "provider_bill", "date": ago(124), "due_date": ago(94),
                          "provider_id": "prov-maple", "network_status_shown": "in_network", "balance_due": 320.0,
                          "lines": [
                              {"visit_id": "v-sick", "description": "Office visit",
                               "billed_charge": 250.0, "insurance_paid": 0.0, "adjustment": 110.0,
                               "patient_amount": 140.0, "patient_paid": 0.0},
                              {"visit_id": "v-follow", "description": "Follow-up visit",
                               "billed_charge": 180.0, "insurance_paid": 0.0, "adjustment": 0.0,
                               "patient_amount": 180.0, "patient_paid": 0.0}]}]},
            documents=[{"id": "eob-follow", "kind": "eob", "from": INSURER, "title": "Explanation of Benefits"},
                       {"id": "bill-maple-2", "kind": "bill", "from": PROVIDERS["prov-maple"]["name"],
                        "title": "Patient statement"}],
            looks=[Look("/visits/v-follow", "The follow-up visit", "A discrepancy: $180.00 asked, $100.00 owed, "
                                                                   "$80.00 at stake, with the evidence."),
                   Look(f"/?year={year}", "Home", "The discrepancy is at the top of what needs attention.")],
            lesson="This is the error CareBack exists to catch: a missed network adjustment, shown with the exact "
                   "lines that disagree."),
        Step(
            "hsa", "Your HSA statement",
            "You paid the clinic's whole $320.00 balance with your HSA card before anyone checked it. Import "
            "the transactions and see what CareBack makes of that payment.",
            arrival="Your HSA administrator's transactions are in.",
            records={"documents": [{
                "id": "pay-maple", "type": "payment", "date": ago(118), "provider_id": "prov-maple",
                "account_id": "acct-hsa", "amount": 320.0, "reference": "HSA-XMP-5521",
                "visit_ids": ["v-sick", "v-follow"]}]},
            documents=[{"id": "pay-maple", "kind": "hsa", "from": "Example HSA administrator",
                        "title": "HSA transactions"}],
            looks=[Look("/visits/v-follow", "The follow-up visit", "Now an $80.00 overpayment from the HSA: money "
                                                                   "to ask back."),
                   Look(f"/providers/prov-maple?year={year}", "The clinic's ledger", "Every bill, EOB and payment with this "
                                                                        "clinic in one running balance.")],
            lesson="CareBack follows the money too: what you paid, from which account, against what you owed."),
        Step(
            "early-bill", "A $900 bill for your MRI",
            "No EOB has come for it yet. Open the bill and import it before you think about paying.",
            arrival="Northside Imaging sent a $900.00 bill for your knee MRI.",
            records={"providers": [_provider("prov-north")],
                     "visits": [visit("v-mri", visit_mri, "prov-north", "service", "Knee MRI")],
                     "documents": [{
                         "id": "bill-north", "type": "provider_bill", "date": ago(50), "due_date": ago(20),
                         "provider_id": "prov-north", "network_status_shown": "in_network", "balance_due": 900.0,
                         "lines": [{"visit_id": "v-mri", "description": "MRI knee without contrast",
                                    "billed_charge": 900.0, "insurance_paid": 0.0, "adjustment": 0.0,
                                    "patient_amount": 900.0}]}]},
            documents=[{"id": "bill-north", "kind": "bill", "from": PROVIDERS["prov-north"]["name"],
                        "title": "Statement"}],
            looks=[Look("/visits/v-mri", "The MRI", "A balance with no EOB behind it, and why that matters "
                                                    "before paying.")],
            lesson="A bill with no EOB may never have gone through insurance. CareBack points that out so you can "
                   "ask before you pay the full price."),
        Step(
            "waiting", "Back from the dermatologist",
            "Your skin check was last week and the insurer hasn't decided the claim yet. Import the summary "
            "so CareBack watches for the EOB.",
            arrival="Your after-visit summary from Clearview Dermatology is in the patient portal.",
            records={"providers": [_provider("prov-clear")],
                     "visits": [visit("v-skin", visit_skin, "prov-clear", "provider_visit", "Skin check")]},
            documents=[{"id": "v-skin", "kind": "summary", "from": PROVIDERS["prov-clear"]["name"],
                        "title": "After-visit summary"}],
            looks=[Look("/visits/v-skin", "The skin check", "Awaiting EOB: nothing to check or pay until the "
                                                            "insurer decides.")],
            lesson="CareBack keeps track of visits still waiting on the insurer, and tells you when one has waited "
                   "too long."),
        Step(
            "receipt", "A pharmacy receipt",
            "Vitamins, paid on your personal card. Import the receipt and see whether your HSA might cover "
            "them.",
            arrival="You kept the receipt from Corner Pharmacy.",
            records={"providers": [_provider("prov-corner")],
                     "visits": [visit("v-shop", visit_shop, "prov-corner", "supplements", "Vitamin D and magnesium")],
                     "documents": [
                         {"id": "rcpt-corner", "type": "receipt", "date": visit_shop, "provider_id": "prov-corner",
                          "visit_id": "v-shop", "total": 42.5,
                          "items": [{"description": "Vitamin D3 2000 IU, 120 ct", "quantity": 1, "amount": 18.0},
                                    {"description": "Magnesium glycinate, 90 ct", "quantity": 1, "amount": 24.5}]},
                         {"id": "pay-corner", "type": "payment", "date": visit_shop, "provider_id": "prov-corner",
                          "account_id": "acct-visa", "amount": 42.5, "visit_ids": ["v-shop"]}]},
            documents=[{"id": "rcpt-corner", "kind": "receipt", "from": PROVIDERS["prov-corner"]["name"],
                        "title": "Receipt"}],
            looks=[Look(f"/tax?year={year}", "HSA and tax", "The year's HSA picture, and purchases that might qualify, always "
                                               "as possibilities, never tax advice.")],
            lesson="CareBack keeps the receipts and flags what might be HSA-eligible, with the reasons."),
        Step(
            "dispute", "Ask for your $80 back",
            "Open the follow-up visit and choose Ask Maple Street Family Medicine. CareBack opens a case and "
            "drafts the letter from the evidence. In the demo nothing is sent.",
            arrival="The clinic overcharged you $80.00 on the follow-up visit.",
            looks=[Look("/visits/v-follow", "The follow-up visit", "Choose Open a case beside the finding, then "
                                                                   "draft the letter."),
                   Look("/cases", "Cases", "Every open dispute with its deadline and next step.")],
            lesson="You stay in charge: CareBack drafts the letter from the evidence, and you decide whether to "
                   "send it."),
    ]
    return steps


def records_through(steps: list[Step], n: int) -> dict:
    """The ingest file of everything that has arrived by step n (1-based), in arrival order."""
    data: dict = {"schema_version": "0.1",
                  "source": {"prepared_by": "CareBack demo", "notes": "Made-up demo data. Not a real household."}}
    for step in steps[:n]:
        for section, items in step.records.items():
            data.setdefault(section, []).extend(items)
    return data


def document_record(steps: list[Step], doc_id: str) -> dict | None:
    for step in steps:
        for item in step.records.get("documents", []):
            if item["id"] == doc_id:
                return item
    return None
