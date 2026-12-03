"""ING-11 on Release 0: the owner scans a card on their own computer. No vault and no sign-in; the scan and its images
are held in memory for the review only, and the confirmed plan is written to settings.json like any Settings edit."""

import json

import pytest
from fastapi.testclient import TestClient

from mhs.data.store import Store
from mhs.web import app as release0
from tests import cards
from tests.test_r1_card_scan import TextOcr, form_values


@pytest.fixture
def owner(config, monkeypatch):
    ocr = TextOcr()
    monkeypatch.setattr(release0, "get_engine", lambda name="stub": ocr)
    client = TestClient(release0.create_app(config))
    store = Store(config.db_path)
    for name in ("Pat Sample", "Jordan Sample", "Alex Sample"):
        store.upsert("member", {"id": "mbr-" + name.split()[0].lower(), "name": name, "aliases": []}, edited=True)
    return client, ocr, store, config


def scan(client, ocr, front, back=None):
    files = {"front": ("front.png", ocr.photo(front), "image/png")}
    if back is not None:
        files["back"] = ("back.png", ocr.photo(back), "image/png")
    return client.post("/coverage/card", files=files, follow_redirects=False)


def test_release0_scans_a_card_and_saves_the_plan_with_plain_identifiers(owner):
    client, ocr, store, config = owner
    assert "Scan your insurance card" in client.get("/coverage").text
    page = client.get("/coverage/card").text
    assert "read on this computer" in page and "stored as codes" not in page
    r = scan(client, ocr, cards.EXAMPLE_FRONT, cards.EXAMPLE_BACK)
    assert r.status_code == 303
    url = r.headers["location"]
    review = client.get(url)
    assert review.status_code == 200 and "XJK123456789" in review.text and "0123456" in review.text
    assert client.get(url + "/front").headers["content-type"] == "image/jpeg"
    done = client.post(url + "/confirm", data=form_values(review.text), follow_redirects=False)
    assert done.status_code == 303 and "saved=1" in done.headers["location"]
    [plan] = store.all("plan")
    assert plan["insurer"] == "Example Health" and plan["group_number"] == "0123456"  # plain: no vault here
    assert plan["member_numbers"]["mbr-pat"]["member_number"] == "XJK123456789"
    assert not plan.get("terms_confirmed")
    assert client.get(url).status_code == 404 and client.get(url + "/front").status_code == 404  # nothing kept
    saved = json.loads(config.settings_file.read_text())
    assert any(p["insurer"] == "Example Health" for p in saved["plans"])
    coverage = client.get("/coverage?year=2026").text
    assert "800-555-0100" in coverage and "XJK123456789" in coverage


def test_release0_cancel_forgets_the_scan(owner):
    client, ocr, store, _ = owner
    url = scan(client, ocr, cards.EXAMPLE_FRONT).headers["location"]
    assert client.post(url + "/cancel", follow_redirects=False).status_code == 303
    assert client.get(url).status_code == 404 and store.all("plan") == []


def test_release0_without_ocr_says_how_to_turn_it_on(config):
    client = TestClient(release0.create_app(config))  # MHS_OCR_ENGINE unset: the stub reads nothing
    r = client.post("/coverage/card", files={"front": ("front.png", TextOcr().photo(cards.EXAMPLE_FRONT),
                                                         "image/png")})
    assert r.status_code == 400 and "MHS_OCR_ENGINE=tesseract" in r.text
