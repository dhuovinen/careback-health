"""The demo walkthrough (ADR-064): every step adds its mock documents and the real pages show the expected
statuses; it is served under /demo with its links kept there; nothing reaches the app's own store or another
visitor's demo; and on Release 1 it needs no sign-in and never touches a signed-in member's household."""

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from mhs.core.reconcile import available_years, build_report
from mhs.data import importer
from mhs.data.memory_store import MemoryStore
from mhs.data.repository import load_dataset
from mhs.web import demo_story
from mhs.web.app import create_app
from mhs.web.demo import Demos, create_demo_app

# What each visit's status is once every step up to it is in (the tour's lessons depend on these).
EXPECTED = {
    "eob": {"v-sick": "balance_outstanding"},
    "bill-matches": {"v-sick": "balance_outstanding"},
    "discrepancy": {"v-sick": "balance_outstanding", "v-follow": "discrepancy"},
    "hsa": {"v-sick": "complete", "v-follow": "discrepancy"},
    "early-bill": {"v-mri": "balance_outstanding"},
    "waiting": {"v-skin": "awaiting_eob"},
    "receipt": {"v-shop": "complete"},
    "dispute": {"v-sick": "complete", "v-follow": "discrepancy", "v-mri": "balance_outstanding",
                "v-skin": "awaiting_eob", "v-shop": "complete"},
}


def statuses(store, today) -> dict[str, str]:
    ds = load_dataset(store)
    return {v.visit["id"]: v.status for y in available_years(ds) for v in build_report(ds, y, today).visits}


@pytest.mark.parametrize("today", [date(2026, 10, 15), date(2027, 1, 20), date(2027, 6, 30)])
def test_each_step_imports_and_reaches_its_status(today):
    """The dates count back from today, so the story must hold whatever day it is, a new plan year included."""
    store = MemoryStore()
    for step in demo_story.story(today):
        if step.records:
            plan = importer.prepare({"schema_version": "0.1", **step.records}, store, step.slug, None)
            assert plan.ok, (step.slug, plan.errors)
            importer.commit(plan, store, None)
        got = statuses(store, today)
        for visit_id, status in EXPECTED[step.slug].items() if step.slug in EXPECTED else ():
            assert got[visit_id] == status, (step.slug, visit_id, got)


def test_every_look_link_names_a_record_that_exists():
    steps = demo_story.story(date(2026, 10, 15))
    data = demo_story.records_through(steps, len(steps))
    visits = {v["id"] for v in data["visits"]}
    providers = {p["id"] for p in data["providers"]}
    for step in steps:
        assert step.looks, step.slug
        for look in step.looks:
            if look.href.startswith("/visits/"):
                assert look.href.split("/")[2].split("?")[0] in visits
            if look.href.startswith("/providers/"):
                assert look.href.split("/")[2].split("?")[0] in providers


@pytest.fixture
def r0(tmp_path, monkeypatch):
    monkeypatch.setenv("MHS_DATA_DIR", str(tmp_path / "data"))
    return TestClient(create_app())


def csrf(html: str) -> str:
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def test_the_tour_adds_each_step_and_every_link_stays_in_the_demo(r0):
    first = r0.get("/demo/tour", follow_redirects=True)
    assert first.url.path == "/demo/tour/1" and "Meet your plan" in first.text
    assert "Nothing here is saved to any account" in first.text
    token = csrf(first.text)
    total = len(demo_story.story())
    for n in range(1, total + 1):
        page = r0.post(f"/demo/tour/{n}/add", data={"csrf_token": token}, follow_redirects=True)
        assert page.status_code == 200 and page.url.path == f"/demo/tour/{n}"
        assert "See what CareBack found" in page.text
        for href in re.findall(r'class="btn[^"]*" href="(/[^"]+)"', page.text):
            assert href.startswith("/demo/"), href
            assert r0.get(href).status_code == 200, href
    for path in ("/demo/", "/demo/visits", "/demo/visits/v-follow", "/demo/providers", "/demo/cases", "/demo/tax",
                 "/demo/plan", "/demo/coverage", "/demo/settings", "/demo/help", "/demo/household"):
        r = r0.get(path)
        assert r.status_code == 200, path
        links = re.findall(rb'(?:href|action|src)="(/[^"]*)"', r.content)
        assert links and all(l.startswith((b"/demo/", b"/static/")) for l in links), (path, links)
    assert "Discrepancy" in r0.get("/demo/visits/v-follow").text


def test_a_step_is_uploaded_then_read_then_confirmed(r0):
    """The document arrives first, then the tour shows what CareBack read, then the member confirms it."""
    page = r0.get("/demo/tour/2")
    token = csrf(page.text)
    assert "Your EOB from Example Health just arrived." in page.text and "Open it" in page.text
    assert "/demo/tour/2/upload" in page.text and "What CareBack read" not in page.text
    assert "/demo/tour/2/add" not in page.text and "See what CareBack found" not in page.text
    read = r0.post("/demo/tour/2/upload", data={"csrf_token": token}, follow_redirects=True)
    assert "What CareBack read" in read.text and "/demo/tour/2/add" in read.text and "See what CareBack found" not in read.text
    assert "Maple Street" not in r0.get("/demo/visits").text  # read, not yet confirmed
    done = r0.post("/demo/tour/2/add", data={"csrf_token": token}, follow_redirects=True)
    assert "See what CareBack found" in done.text and "Added to the demo household" in done.text
    assert "Maple Street" in r0.get("/demo/visits").text
    assert r0.post("/demo/tour/2/upload", data={"csrf_token": "forged"}).status_code == 403


def test_nothing_reaches_the_app_or_its_data_folder(r0, tmp_path):
    token = csrf(r0.get("/demo/tour/1").text)
    r0.post("/demo/tour/9/add", data={"csrf_token": token})
    r0.post("/demo/visits/v-follow/cases", data={"csrf_token": token, "finding": "all"})
    r0.post("/demo/settings/members", data={"csrf_token": token, "name": "Someone"})
    assert "Riley Sample" not in r0.get("/settings").text
    assert "Maple Street" not in r0.get("/visits").text and "Maple Street" in r0.get("/demo/visits").text
    data = tmp_path / "data"
    assert not (data / "documents").exists()
    assert not (data / "settings.json").exists() or "Riley" not in (data / "settings.json").read_text()


def test_visitors_have_their_own_demo_and_forged_posts_are_refused(r0):
    token = csrf(r0.get("/demo/tour/1").text)
    r0.post("/demo/tour/4/add", data={"csrf_token": token})
    assert r0.post("/demo/visits/v-follow/cases", data={"csrf_token": "forged", "finding": "all"}).status_code == 403
    other = TestClient(r0.app)
    assert other.get("/demo/visits/v-follow", follow_redirects=False).headers["location"] == "/demo/tour"
    assert other.post("/demo/tour/4/add", data={"csrf_token": token}, follow_redirects=False).status_code in (303, 403)
    assert "Maple Street" not in other.get("/demo/tour/1").text.split("Meet your plan")[0]


def test_cookies_and_redirects_stay_under_the_prefix(r0):
    r = r0.get("/demo/tour/1")
    assert "Path=/demo" in r.headers["set-cookie"]
    token = csrf(r.text)
    r0.post("/demo/tour/3/add", data={"csrf_token": token})
    switched = r0.post("/demo/view", data={"csrf_token": token, "member": "mem-riley", "next": "/visits"},
                       follow_redirects=False)
    assert switched.headers["location"] == "/demo/visits"
    assert "Path=/demo" in switched.headers["set-cookie"]
    assert r0.get("/demo/uploads", follow_redirects=False).headers["location"] == "/demo/tour"
    assert r0.get("/demo/no-such-page").status_code == 404


def test_restart_and_a_dropped_demo_rebuild_from_the_step():
    demos = Demos()
    client = TestClient(create_demo_app(demos=demos))
    token = csrf(client.get("/tour/1").text)
    client.post("/tour/5/add", data={"csrf_token": token})
    [demo] = demos._demos.values()
    assert demo.added == 5 and len(demo.store.all("visit")) == 2
    demos.end(demo.id)  # another instance, or two hours idle
    page = client.get("/tour/6")
    assert "timed out" in page.text
    client.post("/tour/6/add", data={"csrf_token": csrf(page.text)})
    [demo] = demos._demos.values()
    assert demo.added == 6 and len(demo.store.all("visit")) == 3


def test_demos_are_capped_and_expire():
    demos = Demos(max_demos=3, idle_seconds=60)
    made = [demos.start() for _ in range(5)]
    assert len(demos) == 3 and demos.get(made[0].id) is None and demos.get(made[-1].id) is not None
    made[-1].touched -= 120
    assert demos.get(made[-1].id) is None


@pytest.mark.postgres
def test_release_1_demo_needs_no_sign_in_and_leaves_households_alone(household, app_db):
    from mhs.data.household_store import HouseholdStore
    visitor = household.client()
    tour = visitor.get("/demo/tour", follow_redirects=True)
    assert tour.status_code == 200 and "Meet your plan" in tour.text
    token = csrf(tour.text)
    assert visitor.post("/demo/tour/9/add", data={"csrf_token": token}).status_code == 200
    assert visitor.get("/demo/visits/v-follow").status_code == 200
    assert visitor.get("/visits", follow_redirects=False).headers["location"] == "/signin"  # still signed out
    who = household.enrol("Household")
    member = household.sign_in(who)
    token = csrf(member.get("/demo/tour/1").text)
    member.post("/demo/tour/9/add", data={"csrf_token": token})
    member.post("/demo/visits/v-follow/cases", data={"csrf_token": token, "finding": "all"})
    assert "Maple Street" in member.get("/demo/visits").text
    assert "Maple Street" not in member.get("/visits").text
    store = HouseholdStore(app_db, who.household_id)
    assert store.all("visit") == [] and store.all("plan") == [] and store.all("provider") == []
