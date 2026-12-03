"""UX-12 (ADR-063): the visit page's verdict, "What you owe so far", finding rows, the three cards and the list steps,
read from the household sample (fictional)."""

import re

import pytest

from mhs.web import visit_view
from tests.test_ux import PEDS, report  # noqa: F401  (the fixture)

# The pay line states figures and whom to ask; these would be instructions (UI_GUIDE.md, "What you owe so far").
INSTRUCTIONS = re.compile(r"\b(hold|withhold|should i pay|not yet|no more|don't pay|wait to pay|you can pay)\b", re.I)


def visit(report, visit_id):
    store, rep = report
    vr = rep.visit(visit_id)
    return vr, store.get("plan", vr.visit.get("plan_id", ""))


def test_a_discrepancy_names_the_documents_and_the_amount(report):
    vr, plan = visit(report, PEDS)
    v = visit_view.view(vr, plan, [])
    assert v.verdict == "The bill asks for $433.00, but your insurer says you owe $418.00."
    assert v.verdict_red == "$15.00 is worth a closer look."
    [row] = v.rows
    assert (row.title, row.against_label, row.party_name, row.primary) == \
        ("Missed adjustment", "Against the bill", "Example Pediatrics", True)
    assert row.can_ask and row.can_close


def test_the_eob_comes_first_and_the_x_lands_on_the_record_thats_off(report):
    vr, plan = visit(report, PEDS)
    eob, bill, pay = visit_view.cards(vr, plan)
    assert [c.kind for c in (eob, bill, pay)] == ["eob", "bill", "payment"]
    assert (eob.mark.tone, eob.mark.text, eob.figure) == ("ok", "Adds up", 41800)
    assert (bill.mark.tone, bill.mark.text, bill.figure) == ("x", "Doesn't agree", 43300)
    assert pay.mark.tone == "warn" and pay.figure == 0  # a balance in amber, not a finding
    assert [(r.label, r.amount, r.op) for r in eob.rows] == \
        [("Charged", eob.rows[0].amount, ""), ("Plan discount", eob.rows[1].amount, "-"),
         ("Insurer paid", eob.rows[2].amount, "-"), ("Your share", 41800, "=")]
    assert eob.rows[0].amount - eob.rows[1].amount - eob.rows[2].amount == 41800  # the card shows its math
    assert [r.label for r in bill.rows][-2:] == ["Per the EOB", "Difference"] and bill.rows[-1].amount == 1500


def test_two_findings_add_up_in_the_verdict(report):
    vr, plan = visit(report, "v-2026-04-02-pcp")
    v = visit_view.view(vr, plan, [])
    assert v.verdict == "2 things are worth a closer look:"
    assert v.verdict_red == "$80.00 in all (missed adjustment, overpayment)."
    assert [r.against for r in v.rows] == ["bill", "payment"] and sum(r.primary for r in v.rows) == 1
    assert [c.mark.tone for c in v.cards] == ["ok", "x", "x"]


def test_waiting_for_the_eob_offers_the_upload_first_and_no_claim_under_it(report):
    vr, plan = visit(report, "v-2026-09-28-derm")
    eob, bill, pay = visit_view.cards(vr, plan)
    assert eob.mark.text == "Expected" and eob.empty[0] == "Not on file yet" and eob.upload and eob.no_claim
    assert pay.empty[0] == "Balance unknown" and "nothing owed" not in pay.empty[1].lower()  # never "nothing owed"
    assert eob.empty[1].startswith("Expected by Oct 28.")
    assert [s.label for s in visit_view.steps(vr)] == \
        ["EOB: Expected", "Bill: Waiting", "Paid: Not paid yet", "Settled: Not settled yet"]


def test_an_unfiled_claim_has_a_row_but_no_single_record(report):
    vr, plan = visit(report, "v-2026-07-20-imaging")
    v = visit_view.view(vr, plan, [])
    assert v.rows[0].against == "" and v.rows[0].against_label == "On this visit"
    assert v.verdict.startswith("The bill is here but there's no EOB")
    assert all(c.mark is None or c.mark.tone != "x" for c in v.cards)


def test_a_visit_with_no_claim_checks_the_receipt_on_its_own(report):
    vr, plan = visit(report, "v-2026-06-15-vitamins")
    eob, bill, pay = visit_view.cards(vr, plan)
    assert eob.mark.text == "No claim" and not eob.shown and bill.title == "Receipt" and pay.mark.text == "Agrees"
    assert visit_view.verdict(vr, [])[0] == "The receipt adds up at $42.50, and it's paid."


@pytest.mark.parametrize("visit_id", [PEDS, "v-2026-04-02-pcp", "v-2026-09-28-derm", "v-2026-07-20-imaging",
                                      "v-2026-06-15-vitamins", "v-2026-04-02-lab", "v-2026-02-10-pcp"])
def test_what_you_owe_so_far_states_facts_never_instructions(report, visit_id):
    vr, plan = visit(report, visit_id)
    for sentence in visit_view.owe_so_far(vr, plan):
        assert not INSTRUCTIONS.search(sentence), sentence


def test_cards_are_shown_for_records_on_file_or_expected(report):
    """ADR-063, revised 2026-12-02: no card for a record the visit doesn't need."""
    shown = lambda vid: [c.kind for c in visit_view.cards(*visit(report, vid)) if c.shown]  # noqa: E731
    assert shown(PEDS) == ["eob", "bill", "payment"]
    assert shown("v-2026-06-15-vitamins") == ["bill", "payment"]  # no claim: the receipt and the payment


@pytest.mark.parametrize("visit_id", [PEDS, "v-2026-04-02-pcp", "v-2026-04-02-lab", "v-2026-02-10-pcp",
                                      "v-2026-07-20-imaging", "v-2026-06-15-vitamins"])
def test_the_timeline_ends_at_what_is_still_owed(report, visit_id):
    vr, _ = visit(report, visit_id)
    events = visit_view.timeline(vr, {})
    assert [e.date for e in events] == sorted(e.date for e in events)  # oldest first
    last = next(e.balance for e in reversed(events) if e.balance is not None)
    assert last == vr.settlement.still_owed


def test_the_banner_tells_the_story_with_one_action(report):
    vr, plan = visit(report, PEDS)
    b = visit_view.view(vr, plan, []).banner
    assert (b.tone, b.action, b.party_name) == ("bad", "ask", "Example Pediatrics") and b.ask_finding == "C2:1500"
    two = visit_view.view(*visit(report, "v-2026-04-02-pcp"), []).banner
    assert two.ask_finding == "all"
    waiting = visit_view.view(*visit(report, "v-2026-09-28-derm"), []).banner
    assert waiting.action == "upload" and waiting.title.startswith("Waiting for")
    for vid in (PEDS, "v-2026-04-02-pcp", "v-2026-09-28-derm", "v-2026-07-20-imaging", "v-2026-02-10-pcp"):
        story = visit_view.view(*visit(report, vid), []).banner
        for sentence in [story.title, story.red] + story.body:
            assert not INSTRUCTIONS.search(sentence), sentence


def test_a_charge_difference_alone_doesnt_claim_the_bill_asks_more(report):
    vr, plan = visit(report, PEDS)
    c = vr.findings[0]
    c.kind = "billed_mismatch"  # charges sent to the insurer differ; what you're asked doesn't
    text, red = visit_view.verdict(vr, visit_view.finding_rows(vr, plan)[0])
    assert text == "Charges differ from the claim." and red == "$15.00 is worth a closer look."


def test_a_closed_bill_finding_leaves_the_pay_line(report):
    vr, plan = visit(report, PEDS)
    assert any("more than the EOB" in s for s in visit_view.owe_so_far(vr, plan, visit_view.finding_rows(vr, plan)[0]))
    assert not any("more than the EOB" in s for s in visit_view.owe_so_far(vr, plan, []))


def test_waiting_for_the_second_insurer_says_so(report):
    vr, plan = visit(report, PEDS)
    vr.status, vr.secondary_expected = "awaiting_eob", True
    assert visit_view.verdict(vr, [])[0] == "The first EOB is here. Waiting for your second insurer's EOB."


def test_an_open_case_with_the_same_party_is_where_the_banner_leads(report):
    """No second case: with a case already open with the provider, the banner opens it instead of asking again."""
    from types import SimpleNamespace
    vr, plan = visit(report, "v-2026-04-02-pcp")
    case = SimpleNamespace(id="case-1", party_name=vr.provider["name"], open=True, amount=0,
                           findings=[{"code": "claim_filed", "amount": 1}], case={"opened": "2026-11-14"})
    vr.cases = [case]
    v = visit_view.view(vr, plan, [])
    assert (v.banner.action, v.banner.case) == ("case", case)
    assert all(r.party_case is case for r in v.rows)
