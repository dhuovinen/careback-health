"""In-app feedback (PLT-10, ADR-064): TC-PLT-10-1 to 6."""

import io
import json
import re
import zipfile

import pytest

from mhs.web.household import admin
from mhs.web.household.admin import main as admin_main
from mhs.web.household.feedback import Feedback, clean_path
from tests.conftest import csrf_from
from tests.test_r1_admin import _NoClose, make_owner
from tests.test_r1_social import sign_in_again

pytestmark = pytest.mark.postgres

DESKTOP_UA = "Mozilla/5.0 (Macintosh) TestBrowser/1.0"


def send(client, path="/visits", **fields):
    page = client.get(f"/feedback?from={path}").text
    data = {"category": "problem", "message": "The total looks wrong to me.", "from_path": path,
            "viewport": "1280x720", "csrf_token": csrf_from(page), **fields}
    return client.post("/feedback", data=data, headers={"user-agent": DESKTOP_UA}, follow_redirects=False)


def test_tc_plt_10_1_every_page_links_to_feedback_with_its_path(household):
    m = household.sign_in(household.enrol())
    for path in ("/", "/visits", "/coverage", "/help"):
        text = m.get(path).text
        assert f'href="/feedback?from={path}"' in text, path
        assert ">Send feedback</a>" in text  # the phone's More menu
    assert "data-feedback" not in household.client().get("/signin").text  # nobody signed in: no link
    assert household.client().get("/feedback", follow_redirects=False).headers["location"] == "/signin"


def test_tc_plt_10_2_the_form_names_the_screen_and_what_is_sent(household):
    m = household.sign_in(household.enrol())
    page = m.get("/feedback?from=/visits/v-2026-04-02-pcp%3Fyear%3D2026").text
    assert "A visit" in page and "<code>/visits/v-2026-04-02-pcp</code>" in page  # route named, query dropped
    assert 'name="from_path" value="/visits/v-2026-04-02-pcp"' in page
    assert "data-viewport" in page and "leave out names" in page
    for bad in ("https://evil.example/x", "//evil.example", "/feedback/sent", "javascript:alert(1)"):
        assert 'name="from_path" value=""' in m.get("/feedback", params={"from": bad}).text, bad


def test_tc_plt_10_3_sending_feedback_keeps_the_words_and_the_screen(household, app_db):
    who = household.enrol()
    m = household.sign_in(who)
    r = send(m, "/visits/v-2026-04-02-pcp")
    assert r.status_code == 303 and r.headers["location"] == "/feedback/sent?from=/visits/v-2026-04-02-pcp"
    thanks = m.get(r.headers["location"]).text
    assert "Thank you" in thanks and 'href="/visits/v-2026-04-02-pcp">Back to A visit' in thanks
    [row] = Feedback(app_db).entries()
    assert row["message"] == "The total looks wrong to me." and row["category"] == "problem"
    assert row["page_path"] == "/visits/v-2026-04-02-pcp" and row["screen"] == "/visits/{visit_id}"
    assert row["viewport"] == "1280x720" and row["user_agent"] == DESKTOP_UA
    assert row["email"] is None and row["status"] == "new"  # no email unless the member ticks the box
    send(m, "/coverage", contact_ok="yes", viewport="<script>")
    newest = Feedback(app_db).entries()[0]
    assert newest["email"] == who.email and newest["viewport"] == "" and newest["screen"] == "/coverage"


def test_tc_plt_10_4_problems_are_shown_and_nothing_is_stored(household, app_db):
    m = household.sign_in(household.enrol())
    r = send(m, message="   ")
    assert r.status_code == 400 and "Write a few words" in r.text
    r = send(m, category="other", message="Kept when the form comes back")
    assert r.status_code == 400 and "Kept when the form comes back</textarea>" in r.text
    assert send(m, message="x" * 4001).status_code == 400
    page = m.get("/feedback").text
    r = m.post("/feedback", data={"category": "idea", "message": "hi", "csrf_token": "wrong"})
    assert r.status_code == 403 and csrf_from(page)
    assert Feedback(app_db).entries() == []


def test_tc_plt_10_5_the_owner_reads_it_and_marks_it_done(household, app_db):
    member, owner = household.enrol(), household.enrol()
    make_owner(household, owner)
    m = household.sign_in(member)
    send(m, "/plan", category="idea", message="Let me <b>sort</b> planned visits.")
    assert m.post("/admin/feedback/1", data={"status": "done", "csrf_token": household.csrf(m)}).status_code == 404
    o = sign_in_again(household, owner)
    page = o.get("/admin").text
    assert 'id="feedback"' in page and "Plan ahead" in page and "<code class=\"small\">/plan</code>" in page
    assert "Let me &lt;b&gt;sort&lt;/b&gt; planned visits." in page and "1280x720" in page
    assert member.email not in page  # not asked to be contacted
    fid = Feedback(app_db).entries()[0]["id"]
    r = o.post(f"/admin/feedback/{fid}", data={"status": "done", "csrf_token": csrf_from(page)},
               follow_redirects=False)
    assert r.status_code == 303 and Feedback(app_db).counts() == {"total": 1, "new": 0}
    assert o.post(f"/admin/feedback/{fid}", data={"status": "gone", "csrf_token": csrf_from(page)}).status_code == 400


def test_tc_plt_10_6_mhs_admin_lists_it_as_csv(household, app_db, monkeypatch, capsys):
    who = household.enrol()
    m = household.sign_in(who)
    send(m, "/tax", contact_ok="yes", message="Line one\nLine two, with a comma")
    monkeypatch.setattr(admin, "accounts_from_env", lambda: (_NoClose(app_db), household.accounts))
    admin_main(["feedback", "count"])
    assert capsys.readouterr().out.strip() == "1 (1 new)"
    admin_main(["feedback", "list"])
    out = capsys.readouterr().out
    assert "on HSA and tax (/tax)" in out and f"<{who.email}>" in out and "    Line two, with a comma" in out
    admin_main(["feedback", "list", "--csv"])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("id,sent_utc,status,category,screen,page,message,member,email")
    assert '"Line one' in lines[1] and who.email in "".join(lines)
    fid = Feedback(app_db).entries()[0]["id"]
    admin_main(["feedback", "done", "--id", str(fid)])
    admin_main(["feedback", "list", "--status", "new"])
    assert "No feedback." in capsys.readouterr().out
    with pytest.raises(SystemExit):
        admin_main(["feedback", "done", "--id", "999999"])


def test_feedback_is_in_the_export_and_goes_with_the_member(household, app_db):
    who = household.enrol()
    m = household.sign_in(who)
    send(m, "/help", message="Where do I find my EOBs?")
    r = m.post("/data/export", data={"password": who.password, "csrf_token": household.csrf(m)})
    z = zipfile.ZipFile(io.BytesIO(r.content))
    [sent] = json.loads(z.read("feedback.json"))
    assert sent["message"] == "Where do I find my EOBs?" and sent["page_path"] == "/help"
    assert json.loads(z.read("manifest.json"))["records"]["feedback"] == 1
    with app_db.tx() as c:
        c.execute("DELETE FROM app.members WHERE id = %s", (who.member_id,))
    assert Feedback(app_db).entries() == []


def test_clean_path_keeps_only_same_site_paths():
    assert clean_path("/visits/v-1?year=2026#x") == "/visits/v-1"
    assert clean_path("/") == "/"
    for bad in (None, "", "visits", "//evil.example/x", "https://evil.example", "/a b", "/feedback"):
        assert clean_path(bad) == "", bad
    assert re.match(r"^/", clean_path("/coverage/card"))
