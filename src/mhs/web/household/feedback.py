"""In-app feedback (PLT-10, ADR-064): a member tells the owner what's wrong, confusing or good about a screen.

Every page's header (and the phone's More menu) links to /feedback with the page the member was on. The form shows
what will be sent with their words: the screen's name and route, their screen size and browser, and the app version.
Nothing from the page itself is captured (no amounts, names or records), and the member is asked to leave health
details out. The owner reads it on the admin screen or with `mhs-admin feedback list`; it goes with the member when
they delete their account and is in the household's export.
"""

import os
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.routing import Match

from mhs.data.db import Database

CATEGORIES = {"problem": "Something's wrong", "confusing": "Something's confusing", "idea": "An idea",
              "praise": "Something I like"}
STATUSES = ("new", "done")
MAX_MESSAGE = 4000
MAX_PER_DAY = 30  # per member; plenty for real use, a stop for a stuck script
PATH = re.compile(r"^/[A-Za-z0-9/_.~%-]{0,300}$")
VIEWPORT = re.compile(r"^\d{2,5}x\d{2,5}$")

# The member's names for the app's screens, by route. Routes not listed fall back to the route itself.
SCREENS = {
    "/": "Home", "/visits": "Visits", "/visits/{visit_id}": "A visit", "/visits/{visit_id}/cases/{case_id}": "A case",
    "/plan": "Plan ahead", "/plan/{visit_id}": "A planned visit", "/household": "Household",
    "/coverage": "Coverage", "/coverage/card": "Scan an insurance card", "/coverage/card/{scan_id}": "Card review",
    "/providers": "Providers", "/providers/{group_id}": "A provider", "/charges": "Charges over time",
    "/cases": "Cases", "/tax": "HSA and tax", "/settings": "Settings", "/help": "Help", "/accuracy": "Finding accuracy",
    "/import": "Import a file", "/uploads": "Uploads", "/uploads/{upload_id}": "An upload",
    "/uploads/{upload_id}/review": "Review an upload", "/account": "Account and sign-in", "/consent": "Your consent",
    "/data": "Your data and access log", "/privacy-notice": "Privacy notice", "/connect": "Connect your insurer",
    "/admin": "Admin",
}


def app_version() -> str:
    """The running build: Cloud Run's revision name, or MHS_VERSION where that's set."""
    return (os.environ.get("MHS_VERSION") or os.environ.get("K_REVISION") or "")[:80]


def clean_path(value: str | None) -> str:
    """A same-site path without its query string or fragment, or '' (never another site, never '//host')."""
    path = (value or "").split("?", 1)[0].split("#", 1)[0]
    if not PATH.match(path) or path.startswith("//") or path.startswith("/feedback"):
        return ""
    return path


def screen_of(app: FastAPI, path: str) -> str:
    """The route a path belongs to (e.g. /visits/{visit_id}), so feedback groups by screen and not by record."""
    if not path:
        return ""
    scope = {"type": "http", "path": path, "method": "GET", "root_path": ""}
    for route in app.router.routes:
        match, _ = route.matches(scope)
        if match == Match.FULL and hasattr(route, "path"):
            return route.path
    return ""


def screen_name(screen: str, path: str = "") -> str:
    return SCREENS.get(screen) or screen or path or "Not known"


class Feedback:
    def __init__(self, db: Database):
        self.db = db

    def submit(self, *, household_id: str, member_id: str, category: str, message: str, contact_ok: bool = False,
               page_path: str = "", screen: str = "", viewport: str = "", user_agent: str = "",
               app_version: str = "") -> int:
        with self.db.tx() as c:
            return c.execute(
                "INSERT INTO app.feedback (household_id, member_id, category, message, contact_ok, page_path, screen, "
                "viewport, user_agent, app_version) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (household_id, member_id, category, message, contact_ok, page_path, screen, viewport,
                 user_agent[:300], app_version)).fetchone()["id"]

    def sent_today(self, member_id: str) -> int:
        since = datetime.now(timezone.utc) - timedelta(days=1)
        with self.db.tx() as c:
            return c.execute("SELECT count(*) AS n FROM app.feedback WHERE member_id = %s AND created_at > %s",
                             (member_id, since)).fetchone()["n"]

    def counts(self) -> dict[str, int]:
        with self.db.tx() as c:
            return c.execute("SELECT count(*) AS total, count(*) FILTER (WHERE status = 'new') AS new "
                             "FROM app.feedback").fetchone()

    def entries(self, *, status: str | None = None, limit: int | None = None, since: datetime | None = None) -> list[dict]:
        """Newest first, with the member's name, and their email only when they said they may be contacted."""
        where, args = [], []
        if status:
            where.append("f.status = %s")
            args.append(status)
        if since:
            where.append("f.created_at >= %s")
            args.append(since)
        sql = ("SELECT f.id, f.created_at, f.category, f.message, f.contact_ok, f.page_path, f.screen, f.viewport, "
               "f.user_agent, f.app_version, f.status, m.display_name, "
               "CASE WHEN f.contact_ok THEN m.email END AS email "
               "FROM app.feedback f JOIN app.members m ON m.id = f.member_id"
               + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY f.created_at DESC, f.id DESC")
        if limit:
            sql += " LIMIT %s"
            args.append(limit)
        with self.db.tx() as c:
            return c.execute(sql, args).fetchall()

    def set_status(self, feedback_id: int, status: str) -> bool:
        if status not in STATUSES:
            raise ValueError(status)
        with self.db.tx() as c:
            return c.execute("UPDATE app.feedback SET status = %s WHERE id = %s",
                             (status, feedback_id)).rowcount > 0

    def for_household(self, household_id: str) -> list[dict]:
        """What the household's members sent, for their export."""
        with self.db.tx() as c:
            rows = c.execute("SELECT created_at, category, message, contact_ok, page_path, screen, viewport, "
                             "user_agent, app_version FROM app.feedback WHERE household_id = %s ORDER BY created_at",
                             (household_id,)).fetchall()
        return [{**r, "created_at": r["created_at"].isoformat(timespec="seconds")} for r in rows]


def add_feedback(app: FastAPI, *, feedback: Feedback, page: Callable, member: Callable,
                 check_csrf: Callable) -> None:

    def form(request: Request, status: int = 200, **ctx) -> HTMLResponse:
        path = clean_path(ctx.pop("from_path", None) or request.query_params.get("from"))
        screen = screen_of(app, path)
        return page(request, "feedback.html", status, categories=CATEGORIES, from_path=path, screen=screen,
                    screen_label=screen_name(screen, path), version=app_version(), **ctx)

    @app.get("/feedback", response_class=HTMLResponse)
    def feedback_form(request: Request):
        member(request)
        return form(request, category=request.query_params.get("category", ""))

    @app.post("/feedback", response_class=HTMLResponse)
    def send(request: Request, message: str = Form(""), category: str = Form(""), contact_ok: str = Form(""),
             from_path: str = Form(""), viewport: str = Form(""), csrf_token: str = Form("")):
        session = member(request)
        check_csrf(session, csrf_token)
        message = message.strip()
        keep = {"from_path": from_path, "message": message, "category": category, "contact_ok": contact_ok == "yes"}
        if category not in CATEGORIES:
            return form(request, 400, error="Choose what kind of feedback this is.", **keep)
        if not message:
            return form(request, 400, error="Write a few words about what happened or what you'd like.", **keep)
        if len(message) > MAX_MESSAGE:
            return form(request, 400, error=f"Keep it under {MAX_MESSAGE:,} characters.", **keep)
        if feedback.sent_today(session.member_id) >= MAX_PER_DAY:
            return form(request, 429, error="That's a lot of feedback for one day. Thank you! Please send the rest "
                                            "tomorrow.", **keep)
        path = clean_path(from_path)
        feedback.submit(household_id=session.household_id, member_id=session.member_id, category=category,
                        message=message, contact_ok=contact_ok == "yes", page_path=path, screen=screen_of(app, path),
                        viewport=viewport if VIEWPORT.match(viewport or "") else "",
                        user_agent=request.headers.get("user-agent", ""), app_version=app_version())
        back = f"?from={path}" if path else ""
        return RedirectResponse(f"/feedback/sent{back}", status_code=303)

    @app.get("/feedback/sent", response_class=HTMLResponse)
    def sent(request: Request):
        member(request)
        path = clean_path(request.query_params.get("from"))
        return page(request, "feedback.html", sent=True, from_path=path,
                    screen_label=screen_name(screen_of(app, path), path))


def add_feedback_admin(app: FastAPI, *, feedback: Feedback, owner: Callable, check_csrf: Callable) -> None:
    @app.post("/admin/feedback/{feedback_id}")
    def mark(request: Request, feedback_id: int, status: str = Form(""), csrf_token: str = Form("")):
        session = owner(request)
        check_csrf(session, csrf_token)
        if status not in STATUSES:
            raise HTTPException(400)
        if not feedback.set_status(feedback_id, status):
            raise HTTPException(404)
        return RedirectResponse("/admin#feedback", status_code=303)
