"""The visit page's summary (UX-12, ADR-063): the verdict, "What you owe so far", one row per finding, the three cards
(EOB, provider bill, payment) and the Visits list's four steps, all read from a VisitResult.

Presentation only: `core/` decides what agrees and what doesn't, and this module says it in the page's words. Nothing
here changes a status, a check or an amount. The pay line states figures and whom to ask, never what to do with the
money (UI_GUIDE.md, "What you owe so far").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from mhs.core import disputes
from mhs.core.reconcile import DOCUMENT_LABELS, Check, VisitResult

# Which record a finding is against, by check code. The EOB is the yardstick (ADR-063): the bill and the payments are
# marked against it, and the EOB itself only when its own math fails (C1) or it differs from the plan (REC-06).
# Network status (C3), the unfiled claim and the repeat-service flags have no single record: a row, no card X.
AGAINST = {"C1": "eob", "plan": "eob", "denial": "eob", "cob": "bill",
           "C2": "bill", "duplicate": "bill", "self_pay": "bill", "estimate": "bill",
           "C4": "payment", "settlement": "payment", "refund": "payment"}
EOB_X = {"C1": "Doesn't add up", "plan": "Differs from plan"}
BILL_X = {"C2", "duplicate", "self_pay", "cob"}
PAYMENT_X = {"C4", "settlement", "refund"}
AGAINST_LABEL = {"eob": "Against the EOB", "bill": "Against the bill", "payment": "Against your payments"}
# A title for the failing checks that carry no finding kind (the kind's label is used otherwise).
TITLES = {"C1": "The EOB doesn't add up", "C3": "Network status differs", "self_pay": "The bill doesn't add up",
          "settlement": "Not every dollar is accounted for", "claim_filed": "Claim may not be filed",
          "denial": "Denial looks appealable", "C2": "The bill differs from the EOB",
          "C4": "Paid differs from what you owe", "duplicate": "Duplicate charge"}
# The balance check (C6) is a balance, not a finding: it shows on the payment card in amber.
NOT_A_FINDING = {"C6"}
DONE = ("complete", "resolved")


def money(cents: int | None) -> str:
    if not isinstance(cents, int):
        return "—"
    return f"{'-' if cents < 0 else ''}${abs(cents) / 100:,.2f}"


def short_date(value: str | None) -> str:
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").strftime("%b %-d")
    except ValueError:
        return value or ""


@dataclass
class Mark:
    tone: str  # ok | x | wait | warn | idle
    text: str
    icon: str  # check | x | clock | dash | ring


@dataclass
class Row:
    label: str
    amount: int | None
    op: str = ""  # "-" taken off, "+" added, "=" the result
    bad: bool = False


@dataclass
class Card:
    kind: str  # eob | bill | payment
    title: str
    sub: str = ""
    mark: Mark | None = None
    figure: int | None = None
    figure_label: str = ""
    rows: list[Row] = field(default_factory=list)
    link: tuple[str, str] | None = None  # (href, text)
    empty: tuple[str, str] | None = None  # (title, text) when the record isn't on file
    upload: bool = False  # offer the upload as the card's main action
    no_claim: bool = False  # offer "No insurance claim for this visit" (payment_path: self_pay)
    undo_no_claim: bool = False  # the member chose self-pay: offer Undo
    shown: bool = True  # False: not needed for this visit, left off the page (still feeds the list's steps)
    foot: str = ""  # e.g. the claim number


@dataclass
class FindingRow:
    check: Check
    against: str  # eob | bill | payment | "" (no single card)
    party: str  # provider | insurer
    party_name: str
    primary: bool = False  # the largest open finding carries the page's one blue button
    case: disputes.CaseView | None = None

    @property
    def title(self) -> str:
        return self.check.kind_label or TITLES.get(self.check.code, self.check.name)

    @property
    def against_label(self) -> str:
        return AGAINST_LABEL.get(self.against, "On this visit")

    party_case: disputes.CaseView | None = None  # an open case with the same party, about other findings

    @property
    def can_ask(self) -> bool:
        return self.check.result == "fail" and self.case is None

    @property
    def can_close(self) -> bool:
        return self.check.result == "flag" or (self.check.result == "fail" and self.check.code != "claim_filed"
                                               and self.case is None)


@dataclass
class Step:
    name: str  # EOB | Bill | Paid | Settled
    state: str  # ok | x | wait | none | na
    text: str

    @property
    def label(self) -> str:
        return f"{self.name}: {self.text}"


@dataclass
class VisitView:
    verdict: str
    verdict_red: str  # the part in the red pen: the amount worth a closer look
    owe: list[str]  # "What you owe so far", one sentence each
    rows: list[FindingRow]
    flags: list[FindingRow]  # REC-14 and plan-term flags: worth a closer look, never a status change
    closed: list[FindingRow]
    cards: list[Card]
    lines_differ: bool
    banner: "Banner | None" = None


def in_case(findings: list[dict], check: Check) -> bool:
    return any((f["code"], f["amount"]) == (check.code, check.amount) for f in findings or [])


def insurer_name(plan: dict | None) -> str:
    return (plan or {}).get("insurer") or "your insurer"


def _party(check: Check, provider: str, insurer: str) -> tuple[str, str]:
    party = disputes.party_for([{"kind": check.kind, "code": check.code}])
    return party, insurer if party == "insurer" else provider


def finding_rows(vr: VisitResult, plan: dict | None) -> tuple[list[FindingRow], list[FindingRow], list[FindingRow]]:
    """Open findings (largest first), flags, and the findings the member closed."""
    provider, insurer = vr.provider["name"], insurer_name(plan)

    def row(c: Check) -> FindingRow:
        party, name = _party(c, provider, insurer)
        case = next((k for k in vr.open_cases if in_case(k.findings, c)), None) if c.result == "fail" else None
        same = next((k for k in vr.open_cases if k.party_name == name), None) if case is None else None
        return FindingRow(c, AGAINST.get(c.code, ""), party, name, case=case, party_case=same)

    open_ = sorted((row(c) for c in vr.findings if c.code not in NOT_A_FINDING), key=lambda r: -r.check.amount)
    first = next((r for r in open_ if r.can_ask), None)
    if first:
        first.primary = True
    flags = [row(c) for c in vr.repeat_flags]
    closed = [row(c) for c in vr.checks if c.result == "closed"]
    return open_, flags, closed


def verdict(vr: VisitResult, rows: list[FindingRow]) -> tuple[str, str]:
    """One sentence that names the documents and the amount, in findings language (UI_GUIDE.md)."""
    if rows:
        if len(rows) == 1:
            r = rows[0]
            c = r.check
            if c.code == "C2" and c.kind in ("missed_adjustment", "balance_billing") and vr.insurer_owed is not None \
                    and vr.bill_lines and vr.billed_to_me > vr.insurer_owed:
                return (f"The bill asks for {money(vr.billed_to_me)}, but your insurer says you owe "
                        f"{money(vr.insurer_owed)}.", f"{money(c.amount)} is worth a closer look.")
            if c.code == "claim_filed":
                return ("The bill is here but there's no EOB: the claim may not have been filed.",
                        f"{money(c.amount)} is worth a closer look." if c.amount else "")
            if c.amount:
                return f"{r.title}.", f"{money(c.amount)} is worth a closer look."
            return f"{r.title}. It's worth a closer look.", ""
        kinds = ", ".join(dict.fromkeys(r.title[:1].lower() + r.title[1:] for r in rows))
        total = vr.at_stake or max(r.check.amount for r in rows)
        if total:
            return f"{len(rows)} things are worth a closer look:", f"{money(total)} in all ({kinds})."
        return f"{len(rows)} things are worth a closer look: {kinds}.", ""
    status = vr.status
    needed = [d.label for d in vr.documents if d.state == "expected" and d.blocking]
    if status == "in_dispute":
        parties = sorted({c.party_name for c in vr.open_cases})
        return f"You have an open case with {' and '.join(parties)}.", ""
    if status == "needs_review":
        return "A document was matched to this visit with less certainty. Check that it belongs here.", ""
    if status == "awaiting_eob":
        if vr.claims:  # the first plan has decided; the second plan's EOB is still to come (ALC-05)
            return "The first EOB is here. Waiting for your second insurer's EOB.", ""
        if vr.bill_lines:
            return "The bill is here, but your insurer hasn't decided yet.", ""
        return "Waiting for your insurer's decision (EOB).", ""
    if status in ("awaiting_documents", "missing_documents") and needed:
        what = " and ".join(needed)
        if status == "missing_documents":
            return f"{what} {'is' if len(needed) == 1 else 'are'} overdue.", ""
        return f"Waiting for {what[:1].lower() + what[1:]}.", ""
    if status == "balance_outstanding":
        return (f"The documents agree, and {money(vr.settlement.still_owed)} is still owed to "
                f"{vr.provider['name']}.", "")
    if status == "resolved":
        return "Every finding on this visit is closed.", ""
    if not vr.insured:
        record = "bill" if vr.bill_lines else "receipt"
        return (f"The {record} adds up at {money(vr.billed_to_me)}, and it's paid." if vr.billed_to_me
                else "Nothing is owed for this visit."), ""
    if vr.responsibility:
        return f"Everything agrees at {money(vr.responsibility)}.", ""
    return "Everything agrees, and you owe nothing for this visit.", ""


def owe_so_far(vr: VisitResult, plan: dict | None, rows: list[FindingRow] | None = None) -> list[str]:
    """What the documents say you owe, what's paid and what's still owed, and whom to ask about a difference. Facts
    only: never "pay", "hold" or "wait to pay" (UI_GUIDE.md)."""
    s = vr.settlement
    provider = vr.provider["name"]
    out: list[str] = []
    if vr.insured and not vr.claims:
        if not vr.bill_lines and not s.paid:
            return []
        if vr.bill_lines:
            out.append(f"The bill asks {money(vr.billed_to_me)}.")
        out.append(f"{insurer_name(plan)[:1].upper() + insurer_name(plan)[1:]} hasn't said yet what you owe; "
                   "the EOB will.")
        if s.paid:
            out.append(f"You've paid {money(s.paid)}.")
        return out
    if vr.insured:
        out.append(f"The EOB says you owe {money(vr.insurer_owed)}.")
        if vr.secondary_expected and not vr.secondary_claims:
            out.append("Your second plan may pay part of it; its EOB isn't here yet.")
    elif vr.bill_lines or vr.receipts:
        record = "bill" if vr.bill_lines else "receipt"
        out.append(f"There's no insurance claim, so the {record} sets what you owe: {money(vr.billed_to_me)}.")
    else:
        return []
    out.append(f"You've paid {money(s.paid)}." if s.paid else "Nothing is paid yet.")
    if s.still_owed > 0 and s.paid:
        out.append(f"{money(s.still_owed)} is still owed.")
    elif s.still_owed < 0:
        out.append(f"That's {money(-s.still_owed)} more than you owe; ask {provider} about a refund.")
    bill_open = any(r.check.code == "C2" for r in rows or [])  # a closed or cleared difference isn't repeated
    if bill_open and vr.bill_lines and vr.insurer_owed is not None and vr.billed_to_me - vr.insurer_owed >= 100:
        out.append(f"The bill asks {money(vr.billed_to_me - vr.insurer_owed)} more than the EOB; "
                   f"ask {provider} about it.")
    return out


def _fails(vr: VisitResult, codes) -> list[Check]:
    return [c for c in vr.findings if c.code in codes]


def _state(vr: VisitResult, kind: str) -> str:
    return next((d.state for d in vr.documents if d.kind == kind), "not_applicable")


def eob_card(vr: VisitResult, plan: dict | None) -> Card:
    card = Card("eob", "Insurer's EOB", "The others are checked against this")
    if not vr.insured:  # shown only when it carries something to say: the member's "no claim", with Undo
        card.mark = Mark("idle", "No claim", "dash")
        card.empty = ("No insurance claim", "You said this visit has no insurance claim. The bill is checked "
                                            "on its own.")
        card.undo_no_claim = True
        card.sub = ""
        card.shown = False  # no claim: the header says so, with Undo when the member chose it (mock-up, Dental)
        return card
    if not vr.claims:
        if vr.awaiting_eob:
            due = date.fromisoformat(vr.visit["date"]) + timedelta(days=vr.waiting_days)
            card.mark = Mark("wait", "Expected", "clock")
            text = f"Expected by {due:%b} {due.day}. CareBack will flag it if it hasn't arrived by then."
        else:
            card.mark = Mark("warn", "Overdue", "clock")
            text = f"It's {vr.age - vr.waiting_days} days past the usual {vr.waiting_days}. " \
                   f"Ask {insurer_name(plan)} whether the claim was filed."
        card.empty = ("Not on file yet", text)
        card.upload = card.no_claim = True
        return card
    eob = vr.eob or {}
    x = _fails(vr, EOB_X)
    card.mark = Mark("x", EOB_X[x[0].code], "x") if x else Mark("ok", "Adds up", "check")
    card.figure, card.figure_label = eob.get("patient_responsibility"), \
        f"you owe, per the EOB of {short_date(eob.get('date'))}"
    billed, allowed = eob.get("billed"), eob.get("allowed")
    card.rows = [Row("Charged", billed)]
    if isinstance(billed, int) and isinstance(allowed, int) and billed != allowed:
        card.rows.append(Row("Plan discount", billed - allowed, "-"))
    card.rows.append(Row("Insurer paid", eob.get("insurer_paid"), "-"))
    if vr.secondary_paid:
        card.rows.append(Row("Second insurer paid", vr.secondary_paid, "-"))
    if eob.get("not_covered"):
        card.rows.append(Row("Not covered", eob.get("not_covered"), "", bad=bool(_fails(vr, {"denial"}))))
    card.rows.append(Row("Your share", eob.get("patient_responsibility"), "=", bad=bool(x)))
    if len(vr.claims) > 1:
        card.sub = f"{len(vr.claims)} claims, added up. The others are checked against these"
    filed = next((c for c in vr.claims if c.get("stored_file")), None)
    card.foot = f"Claim {eob.get('claim_number')}" if eob.get("claim_number") else ""
    card.link = (f"/files/{filed['id']}", "View the EOB") if filed else ("#documents", "The EOB's details")
    return card


def bill_card(vr: VisitResult) -> Card:
    card = Card("bill", "Provider bill")
    state = _state(vr, "bill")
    if not vr.bill_lines:
        receipt = next((r for r in vr.receipts), None)
        if receipt and state != "expected":
            card.title, card.sub = "Receipt", f"{short_date(receipt.get('date'))}, in place of a bill"
            card.mark = Mark("ok", "On file", "check")
            card.figure, card.figure_label = sum(r.get("total") or 0 for r in vr.receipts), "on the receipt"
            card.link = (f"/files/{receipt['id']}", "View the receipt") if receipt.get("stored_file") \
                else ("#documents", "The receipt's details")
        elif state == "expected":
            card.mark = Mark("wait", "Expected", "clock")
            card.empty = ("Not on file yet", "Upload the statement when it comes.")
            card.upload = True
        elif vr.insured and not vr.claims:
            card.mark = Mark("wait", "Waiting", "clock")
            card.empty = ("Not on file yet", "The provider's statement usually follows the EOB. Upload it if "
                                             "you already have one.")
            card.upload = True
        else:  # no bill needed: the card isn't shown (ADR-063, 2026-12-02)
            card.mark = Mark("idle", "Not needed", "dash")
            card.shown = False
        return card
    bill, line = vr.bill_lines[0]
    x = _fails(vr, BILL_X)
    if x:
        card.mark = Mark("x", "Doesn't add up" if x[0].code == "self_pay" else "Doesn't agree", "x")
    elif not vr.insured:
        card.mark = Mark("ok", "Adds up", "check")
    elif not vr.claims:
        card.mark = Mark("wait", "Can't check yet", "clock")
    else:
        card.mark = Mark("ok", "Agrees", "check")
    card.sub = f"Statement, {short_date(bill.get('date'))}"
    if len(vr.bill_lines) > 1:
        card.sub += f" · {len(vr.bill_lines)} statements"
    card.figure, card.figure_label = vr.billed_to_me, "asked of you"
    charge = line.get("billed_charge")
    if charge is None and line.get("items"):
        charge = sum(i.get("charge") or 0 for i in line["items"])
    card.rows = [Row("Charged", charge)] if charge is not None else []
    if line.get("adjustment") is not None:
        card.rows.append(Row("Adjustments", line["adjustment"], "-", bad=bool(x) and not line["adjustment"]))
    if line.get("insurance_paid"):
        card.rows.append(Row("Insurer paid", line["insurance_paid"], "-"))
    card.rows.append(Row("Asked of you", vr.billed_to_me, "=", bad=bool(x)))
    if x and vr.insurer_owed is not None:
        card.rows.append(Row("Per the EOB", vr.insurer_owed))
        gap = vr.billed_to_me - vr.insurer_owed
        if gap:
            card.rows.append(Row("Difference", gap, "+" if gap > 0 else "", bad=True))
    card.link = (f"/files/{bill['id']}", "View the bill") if bill.get("stored_file") \
        else ("#documents", "The bill's details")
    return card


def payment_card(vr: VisitResult) -> Card:
    s = vr.settlement
    payments = [a for a in vr.allocations if not a.refund]
    hsa_only = bool(s.paid) and s.paid_hsa == s.paid
    card = Card("payment", "HSA payment" if hsa_only else "Payments")
    x = _fails(vr, PAYMENT_X)
    known = vr.claims or vr.bill_lines or vr.receipts or not vr.insured  # something says what's owed
    owes_label = "You owe per the EOB" if vr.insurer_owed is not None else "Asked of you"
    card.link = ("#timeline", "The timeline")
    if not payments:
        card.title = "Payment"
        if x:
            card.mark = Mark("x", "Doesn't agree", "x")
        if not known:  # never "nothing owed" before anything says what is owed
            card.mark = card.mark or Mark("idle", "Pending documents", "clock")
            card.empty = ("Balance unknown", "No payments are recorded. What you owe isn't known until the EOB "
                                             "or the bill arrives.")
        elif vr.awaiting_eob:
            card.mark = card.mark or Mark("wait", "Waiting for the EOB", "clock")
            card.empty = ("Not paid yet", "The EOB will say what you owe.")
        elif vr.responsibility <= 0:
            card.mark = card.mark or Mark("ok", "Nothing owed", "check")
            card.empty = ("Nothing to pay", "The documents say you owe nothing for this visit.")
        else:
            card.mark = card.mark or Mark("warn", f"Still owed {money(s.still_owed)}", "clock")
            card.figure, card.figure_label = 0, "paid so far"
            card.rows = [Row(owes_label, vr.responsibility), Row("Paid", 0, "-"),
                         Row("Still owed", s.still_owed, "=")]
        return card
    if x:
        card.mark = Mark("x", "Doesn't agree", "x")
    elif s.still_owed > 0:
        card.mark = Mark("warn", f"Still owed {money(s.still_owed)}", "clock")
    else:
        card.mark = Mark("ok", "Agrees", "check")
    latest = max(a.payment.get("date") or "" for a in payments)
    card.sub = f"{len(payments)} payment{'s' if len(payments) != 1 else ''}, {short_date(latest)}"
    card.figure, card.figure_label = s.paid, "paid from your HSA" if hsa_only else "paid"
    card.rows = [Row(owes_label, vr.responsibility), Row("Paid", s.paid, "-")]
    if s.refunds:
        card.rows.append(Row("Refunded to you", s.refunds, "+"))
    if s.write_offs:
        card.rows.append(Row("Written off by the provider", s.write_offs, "-"))
    if s.still_owed < 0:
        card.rows.append(Row("Credit due to you", -s.still_owed, "=", bad=True))
    else:
        card.rows.append(Row("Still owed", s.still_owed, "="))
    receipt = next((r for r in vr.receipts if r.get("stored_file")), None)
    if receipt:
        card.link = (f"/files/{receipt['id']}", "View the receipt")
    return card


def cards(vr: VisitResult, plan: dict | None) -> list[Card]:
    """The records on file or expected, in the order EOB, bill, payment (ADR-063, revised 2026-12-02). A card
    that isn't shown still feeds the Visits list's steps."""
    return [eob_card(vr, plan), bill_card(vr), payment_card(vr)]


@dataclass
class Banner:
    tone: str  # bad (findings) | warn (a case, a balance, a document overdue) | info (waiting) | good
    title: str
    red: str = ""  # the amount in the red pen
    body: list[str] = field(default_factory=list)
    action: str = ""  # ask | case | upload | ""
    ask_finding: str = ""  # the form value: "code:amount", or "all"
    party_name: str = ""
    case: disputes.CaseView | None = None


def banner(vr: VisitResult, plan: dict | None, rows: list[FindingRow]) -> Banner:
    """The visit's situation as a short story with one main action (ADR-063, revised 2026-12-02). Facts and their
    consequences only, never what to do with the money (UI_GUIDE.md)."""
    provider, insurer = vr.provider["name"], insurer_name(plan)
    owe = owe_so_far(vr, plan, rows)
    open_cases = vr.open_cases
    if rows and any(r.can_ask for r in rows):
        title, red = verdict(vr, rows)
        b = Banner("bad", title, red, owe)
        askable = [r for r in rows if r.can_ask]
        b.body += deadline_facts(vr)
        if len(askable) == 1:
            r = askable[0]
            b.body = [r.check.detail[:1].upper() + r.check.detail[1:].rstrip(".") + "."] + owe + deadline_facts(vr)
            b.action, b.ask_finding, b.party_name = "ask", f"{r.check.code}:{r.check.amount}", r.party_name
        else:
            party = disputes.party_for([{"kind": r.check.kind, "code": r.check.code} for r in askable])
            b.action, b.ask_finding = "ask", "all"
            b.party_name = insurer if party == "insurer" else provider
        open_with = next((c for c in open_cases if c.party_name == b.party_name), None)
        if open_with:  # a case with them is already open: lead there, never to a second case
            b.action, b.case = "case", open_with
        return b
    if open_cases:
        c = open_cases[0]
        b = Banner("warn", f"In dispute with {c.party_name}", body=[])
        b.body.append(f"You opened a case on {short_date(c.case.get('opened'))}"
                      f"{' about ' + money(c.amount) if c.amount else ''}.")
        b.body += deadline_facts(vr)
        b.body.append(f"{c.party_name} hasn't given an outcome yet." if c.open else "")
        b.body += owe
        b.action, b.case = "case", c
        return b
    if vr.insured and (not vr.claims or (vr.secondary_expected and not vr.secondary_claims)):
        if vr.claims:
            b = Banner("info", "The first EOB is here. Waiting for your second insurer's EOB.", body=owe)
        elif vr.awaiting_eob:
            b = Banner("info", f"Waiting for {insurer}'s decision (EOB)", body=[
                f"The visit was {vr.age} day{'s' if vr.age != 1 else ''} ago; most claims are decided within "
                f"{vr.waiting_days} days."] + owe)
        else:
            b = Banner("warn", f"The EOB from {insurer} is overdue", body=[
                f"The visit was {vr.age} days ago, past the usual {vr.waiting_days}. No EOB is on file, so what "
                f"you owe isn't known. {insurer[:1].upper() + insurer[1:]} can say whether the claim was filed."]
                + owe)
        b.action = "upload"
        return b
    if vr.status == "needs_review":
        return Banner("warn", "Check a document matched to this visit", body=owe)
    if vr.status in ("awaiting_documents", "missing_documents"):
        title, _ = verdict(vr, [])
        return Banner("warn", title, body=owe, action="upload")
    if vr.status == "balance_outstanding" or vr.settlement.still_owed > 0:
        b = Banner("warn", f"{money(vr.settlement.still_owed)} still owed to {provider}", body=owe)
        if vr.balance_age:
            b.body.append(f"First asked {vr.balance_age} days ago.")
        return b
    title, _ = verdict(vr, [])
    return Banner("good", title, body=owe)


def deadline_facts(vr: VisitResult) -> list[str]:
    """Appeal and No Surprises Act deadlines (DSP-05), as dates: the member decides what to do."""
    out = []
    for d in vr.deadlines:
        left = "passed" if d.passed else f"{d.days_left} day{'s' if d.days_left != 1 else ''} left"
        out.append(f"{d.label} by {_long(d.due)} ({left}).")
    return out


def _long(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}"


@dataclass
class Event:
    date: str
    what: str
    detail: str = ""
    source: str = ""
    amount: int | None = None
    sign: str = ""  # + adds to what you owe, - takes away
    balance: int | None = None  # what you still owe the provider after this event; negative is a credit
    tone: str = ""  # bad | warn | ""


def timeline(vr: VisitResult, accounts: dict[str, dict], notes: list[dict] | None = None) -> list[Event]:
    """The visit's events, oldest first, with what you still owe the provider after each one (ADR-063, revised
    2026-12-02). The last balance is the settlement's still owed."""
    raw: list[tuple[str, int, Event, str, int]] = []  # (date, order, event, effect, amount)
    raw.append((vr.visit["date"], 0, Event(vr.visit["date"], "Visit", vr.visit.get("description") or "",
                                           vr.provider["name"]), "", 0))
    for e in vr.claims:
        if e.get("received_date"):
            raw.append((e["received_date"], 1, Event(e["received_date"], "The insurer received the claim",
                                                     source=e.get("claim_number") or ""), "", 0))
        owed = e.get("patient_responsibility") or 0
        raw.append((e["date"], 3, Event(e["date"], "Insurance decision (EOB)",
                                        f"You owe {money(owed)} of {money(e.get('billed'))} charged",
                                        f"Claim {e['claim_number']}" if e.get("claim_number") else "", owed, ""),
                    "eob", owed))
    for e in vr.secondary_claims:
        owed = e.get("patient_responsibility") or 0
        raw.append((e["date"], 3, Event(e["date"], "Second insurer's decision (EOB)",
                                        f"Paid {money(e.get('insurer_paid'))}; you owe {money(owed)}",
                                        amount=owed), "eob2", owed))
    bad_bill = bool(_fails(vr, BILL_X))
    for i, (bill, line) in enumerate(reversed(vr.bill_lines)):
        asks = line.get("patient_amount") or 0
        latest = i == len(vr.bill_lines) - 1
        raw.append((bill["date"], 2, Event(bill["date"], "Provider statement", f"Asks {money(asks)}", "Statement",
                                           asks, "", tone="bad" if bad_bill and latest else ""), "bill", asks))
    for r in vr.receipts:
        raw.append((r["date"], 2, Event(r["date"], "Receipt", source="Receipt", amount=r.get("total")), "bill",
                    r.get("total") or 0))
    for a in vr.allocations:
        account = accounts.get(a.payment.get("account_id"), {}).get("name", a.payment.get("account_id") or "")
        chips = [c for c, on in (("more than owed", a.surplus), ("split by you", a.source == "member"),
                                 ("split per statement", a.source == "statement")) if on]
        if a.refund:
            raw.append((a.payment["date"], 4, Event(a.payment["date"], "Refund", ", ".join(chips), account,
                                                    a.amount, "+"), "refund", a.amount))
        else:
            raw.append((a.payment["date"], 4, Event(a.payment["date"], "Payment", ", ".join(chips), account,
                                                    a.amount, "-", tone="bad" if a.surplus else ""), "pay",
                        a.amount))
    for c in vr.cases:
        for h in c.case.get("history") or []:
            what = {"open": f"Case opened with {c.party_name}", "contacted": "Case: contacted",
                    "waiting": "Case: waiting on them", "resolved": "Case resolved"}[h["status"]]
            note = h.get("note") or (c.case.get("note", "") if h["status"] == "open" else "")
            raw.append((h["date"], 5, Event(h["date"], what, note, tone="warn"
                                            if h["status"] == "open" else ""), "", 0))
    for kind, choice in (vr.visit.get("documents") or {}).items():
        state = {"expected": "you expect one", "not_applicable": "not needed"}.get(choice.get("state"), "")
        if state and choice.get("since"):
            raw.append((choice["since"], 6, Event(choice["since"], f"{DOCUMENT_LABELS.get(kind, kind)}: {state}",
                                                  "Set by you"), "", 0))
    for f in vr.visit.get("closed_findings") or []:
        raw.append((f["closed"], 6, Event(f["closed"], "Finding closed by you",
                                          f"{money(f['amount'])}" + (f": {f['reason']}" if f.get("reason") else "")),
                    "", 0))
    for n in notes or []:  # the contact log and notes about this visit (DSP-03)
        if n.get("visit_id") == vr.id:
            how = " · ".join((n[k] or "").replace("_", " ").capitalize() for k in ("channel", "direction")
                             if n.get(k))
            who = ", ".join(x for x in (n.get("person"), n.get("reference") and f"ref. {n['reference']}") if x)
            raw.append((n["date"], 7, Event(n["date"], f"Note{' (' + how + ')' if how else ''}",
                                            n["text"] + (f" ({who})" if who else "")), "", 0))
    raw.sort(key=lambda t: (t[0], t[1]))
    eob_total = eob2 = bill_ask = None
    paid = 0
    out = []
    for _, _, ev, effect, amount in raw:
        if effect == "eob":
            eob_total = (eob_total or 0) + amount
        elif effect == "eob2":
            eob2 = amount
        elif effect == "bill":
            bill_ask = amount
        elif effect == "pay":
            paid += amount
        elif effect == "refund":
            paid -= amount
        if effect:
            basis = eob2 if eob2 is not None else eob_total if eob_total is not None else bill_ask
            if basis is not None:
                ev.balance = basis - paid
        out.append(ev)
    if vr.settlement.write_offs:
        last = vr.bill_lines[0][0]["date"] if vr.bill_lines else vr.visit["date"]
        balance = next((e.balance for e in reversed(out) if e.balance is not None), None)
        out.append(Event(last, "Written off by the provider", source="Statement", amount=vr.settlement.write_offs,
                         sign="-", balance=None if balance is None else balance - vr.settlement.write_offs))
    return out


def view(vr: VisitResult, plan: dict | None, lines: list[dict]) -> VisitView:
    rows, flags, closed = finding_rows(vr, plan)
    text, red = verdict(vr, rows)
    return VisitView(text, red, owe_so_far(vr, plan, rows), rows, flags, closed, cards(vr, plan),
                     any(r.get("disagree") for r in lines), banner(vr, plan, rows))


_STEP_STATE = {"ok": "ok", "x": "x", "wait": "wait", "warn": "wait", "idle": "na"}


def steps(vr: VisitResult) -> list[Step]:
    """The Visits list's four steps (ADR-063): EOB, bill, paid, settled, each with words for its mark."""
    eob, bill, pay = cards(vr, None)

    def from_card(name: str, card: Card, missing: str = "Not on file yet") -> Step:
        if card.mark and card.mark.text == "Overdue":
            return Step(name, "none", "Overdue")
        if card.mark and not (card.kind == "payment" and card.mark.tone in ("idle", "wait")):
            return Step(name, _STEP_STATE[card.mark.tone], card.mark.text)
        if card.mark and card.mark.tone == "wait" and card.kind != "payment":
            return Step(name, "wait", card.mark.text)
        return Step(name, "none", missing)

    open_findings = [c for c in vr.findings if c.code not in NOT_A_FINDING]
    if vr.status in DONE:
        settled = Step("Settled", "ok", "Settled")
    elif open_findings:
        settled = Step("Settled", "x", "Worth a closer look")
    else:
        settled = Step("Settled", "wait", "Not settled yet")
    return [from_card("EOB", eob), from_card("Bill", bill), from_card("Paid", pay, "Not paid yet"), settled]
