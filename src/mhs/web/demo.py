"""The demo walkthrough (ADR-064): the real pages over a made-up household that lives only in memory.

`/demo/tour` steps a visitor through the story in `demo_story.py`. Each step shows the mock documents that arrive
(an EOB, a statement, an HSA export, a receipt) with an Upload button, then what CareBack read from them with a
Confirm button that adds them, as a real upload goes. Then the visitor opens the real pages (Home, the visit, the ledger, Cases) to see what changed. The pages are
`add_pages` mounted over a `MemoryStore`, so they behave exactly like the app, but:

- nothing reaches a database, a file, the vault, the worker queue or anyone's household: a demo has no session,
  no household and no access to the app's stores, whoever opens it, signed in or not;
- a visitor's records are kept in this process's memory for two hours after their last request, at most
  `MAX_DEMOS` at a time, then dropped; a visitor whose demo was dropped (a restart, another Cloud Run instance)
  rebuilds it by adding the step's documents again, which adds every earlier step too;
- the demo app thinks it is at the root; `Prefixed` serves it under `/demo` and rewrites its links, redirects and
  cookies to stay there, so the app's own pages and cookies are never touched.
"""

import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import date
from threading import Lock

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from mhs.data import importer
from mhs.data.memory_store import MemoryStore
from mhs.web import demo_story
from mhs.web.pages import add_pages, make_templates, money_text

PREFIX = "/demo"
COOKIE = "mhs_demo"
IDLE_SECONDS = 2 * 60 * 60
MAX_DEMOS = 500
ACCOUNT_NUMBER = "XMP-ACCT-0042"  # made up, for the demo's letters


@dataclass
class Demo:
    id: str
    csrf: str
    today: date
    store: MemoryStore = field(default_factory=MemoryStore)
    added: int = 0  # steps whose documents have been added
    uploaded: set[int] = field(default_factory=set)  # steps whose documents were uploaded, waiting to be confirmed
    previews: dict = field(default_factory=dict)
    touched: float = field(default_factory=time.monotonic)

    @property
    def steps(self) -> list[demo_story.Step]:
        return demo_story.story(self.today)

    def add_through(self, n: int) -> None:
        """Add the documents of every step up to n that isn't in yet, the way an import adds them."""
        steps = self.steps
        for i in range(self.added + 1, min(n, len(steps)) + 1):
            records = steps[i - 1].records
            if records:
                data = {"schema_version": "0.1",
                        "source": {"prepared_by": "CareBack demo", "notes": "Made-up demo data."}, **records}
                plan = importer.prepare(data, self.store, f"Demo step {i}: {steps[i - 1].title}", None)
                importer.commit(plan, self.store, NoFiles())
            self.added = i


class NoFiles:
    """Attached files on a demo import are read for the preview and then dropped: nothing is kept."""

    def save(self, doc_id: str, name: str, data: bytes) -> dict:
        return {}


class Demos:
    """The visitors' demos, in this process only."""

    def __init__(self, max_demos: int = MAX_DEMOS, idle_seconds: int = IDLE_SECONDS):
        self._demos: dict[str, Demo] = {}
        self._lock = Lock()
        self.max_demos, self.idle_seconds = max_demos, idle_seconds

    def get(self, demo_id: str | None) -> Demo | None:
        with self._lock:
            self._expire()
            demo = self._demos.get(demo_id or "")
            if demo is not None:
                demo.touched = time.monotonic()
            return demo

    def start(self) -> Demo:
        demo = Demo(id=secrets.token_urlsafe(24), csrf=secrets.token_urlsafe(24), today=date.today())
        with self._lock:
            self._expire()
            while len(self._demos) >= self.max_demos:
                oldest = min(self._demos.values(), key=lambda d: d.touched)
                del self._demos[oldest.id]
            self._demos[demo.id] = demo
        return demo

    def end(self, demo_id: str | None) -> None:
        with self._lock:
            self._demos.pop(demo_id or "", None)

    def __len__(self) -> int:
        return len(self._demos)

    def _expire(self) -> None:
        cutoff = time.monotonic() - self.idle_seconds
        for key in [k for k, d in self._demos.items() if d.touched < cutoff]:
            del self._demos[key]


class NoDemo(Exception):
    """The visitor has no demo (or it was dropped): they start one on the tour."""


class DemoHost:
    """PagesHost for the demo: the visitor's in-memory store, and nothing else."""

    path_import = False
    card_scan = False  # the card scan needs OCR and the vault: not in the demo

    def __init__(self, demos: Demos, cookie_secure: bool):
        self.demos, self.cookie_secure = demos, cookie_secure

    def demo(self, request: Request) -> Demo:
        demo = getattr(request.state, "demo", None) or self.demos.get(request.cookies.get(COOKIE))
        if demo is None:
            raise NoDemo()
        request.state.demo = demo
        return demo

    def store(self, request: Request) -> MemoryStore:
        return self.demo(request).store

    def check_form(self, request: Request, form) -> None:
        token = form.get("csrf_token")
        if not token or not secrets.compare_digest(str(token), self.demo(request).csrf):
            raise HTTPException(403)

    def settings_saved(self, store) -> None:
        pass

    def file_response(self, store, doc: dict) -> Response:
        raise HTTPException(404)  # demo documents have no stored file; the tour shows them instead

    def document_files(self, request: Request) -> NoFiles:
        return NoFiles()

    def save_preview(self, request: Request, preview: dict) -> str:
        token = secrets.token_urlsafe(16)
        self.demo(request).previews = {token: preview}
        return token

    def load_preview(self, request: Request, token: str) -> dict | None:
        return self.demo(request).previews.pop(token, None)

    def record_view(self, request: Request, kind: str, record_id: str, action: str = "view") -> None:
        pass

    def reveal(self, request: Request, store, value):
        return value

    def cards_for(self, request: Request, store, plan_ids: list[str]) -> dict[str, list[dict]]:
        return {}

    def identifiers(self, request: Request, store, visit) -> dict[str, str]:
        return {"member_number": demo_story.MEMBER_ID, "account_number": ACCOUNT_NUMBER}

    def default_import_path(self) -> str:
        return ""

    def resolve_import_path(self, text: str):
        raise ValueError("Import by path isn't available in the demo.")


# --- the mock paper ---------------------------------------------------------------------------------------------

def _money(value) -> str:
    return money_text(round(float(value) * 100)) if value is not None else ""


def paper(steps: list[demo_story.Step], spec: dict) -> dict:
    """What a mock document shows, and what CareBack reads from it: {"rows": [(label, value)], "table": {...}}."""
    kind = spec["kind"]
    out: dict = {**spec, "fields": [], "table": None, "note": ""}
    if kind == "card":
        out["fields"] = [("Member", demo_story.MEMBER), ("Member ID", demo_story.MEMBER_ID),
                         ("Plan", "Example HDHP 1700"), ("Deductible", "$1,700 individual, $3,400 family"),
                         ("Out-of-pocket maximum", "$5,000 individual, $10,000 family"),
                         ("Coinsurance", "20% after the deductible"), ("HSA eligible", "Yes")]
        return out
    if kind == "summary":
        visit = next(v for s in steps for v in s.records.get("visits", []) if v["id"] == spec["id"])
        out["fields"] = [("Patient", demo_story.MEMBER), ("Date of visit", visit["date"]),
                         ("Reason", visit["description"]), ("Billed to", demo_story.INSURER)]
        out["note"] = "Not a bill. Your insurer will send an Explanation of Benefits."
        return out
    doc = demo_story.document_record(steps, spec["id"]) or {}
    provider = demo_story.PROVIDERS.get(doc.get("provider_id", ""), {}).get("name", "")
    if kind == "eob":
        out["fields"] = [("Member", demo_story.MEMBER), ("Member ID", demo_story.MEMBER_ID),
                         ("Provider", provider), ("Claim number", doc["claim_number"]),
                         ("Processed", doc["date"]), ("Network", "In network")]
        out["table"] = {"head": ["Date", "Service", "Billed", "Plan allowed", "Plan paid", "You owe"],
                        "rows": [[l["service_date"], f'{l["description"]} ({l["code"]})', _money(l["billed"]),
                                  _money(l["allowed"]), _money(l["insurer_paid"]),
                                  _money(l["patient_responsibility"])] for l in doc["lines"]],
                        "total": ["Total", "", _money(doc["billed"]), _money(doc["allowed"]),
                                  _money(doc["insurer_paid"]), _money(doc["patient_responsibility"])]}
        out["note"] = (f"This is not a bill. Applied to your deductible: {_money(doc['deductible'])}. "
                       f"Network discount: {_money(doc['adjustment'])}.")
    elif kind == "bill":
        visits = {v["id"]: v for s in steps for v in s.records.get("visits", [])}
        out["fields"] = [("Patient", demo_story.MEMBER), ("Account", ACCOUNT_NUMBER),
                         ("Statement date", doc["date"]), ("Due by", doc.get("due_date", ""))]
        out["table"] = {"head": ["Date", "Service", "Charges", "Insurance paid", "Adjustments", "Your share"],
                        "rows": [[visits[l["visit_id"]]["date"], l["description"], _money(l.get("billed_charge")),
                                  _money(l.get("insurance_paid")), _money(l.get("adjustment")),
                                  _money(l["patient_amount"])] for l in doc["lines"]],
                        "total": ["Amount due", "", "", "", "", _money(doc["balance_due"])]}
    elif kind == "hsa":
        out["fields"] = [("Account", "HSA ending 0042")]
        out["table"] = {"head": ["Date", "Description", "Type", "Amount"],
                        "rows": [[doc["date"], f"Card purchase: {provider.upper()}", "Distribution",
                                  f"-{_money(doc['amount'])}"]],
                        "total": None}
    elif kind == "receipt":
        out["fields"] = [("Date", doc["date"]), ("Paid with", "Visa ending 1111")]
        out["table"] = {"head": ["Item", "Qty", "Amount"],
                        "rows": [[i["description"], str(i["quantity"]), _money(i["amount"])] for i in doc["items"]],
                        "total": ["Total", "", _money(doc["total"])]}
    return out


def reads(steps: list[demo_story.Step], step: demo_story.Step) -> list[tuple[str, str]]:
    """What CareBack reads from the step's documents, as the review page would list it."""
    out: list[tuple[str, str]] = []
    for kind, items in step.records.items():
        for rec in items:
            if kind == "plans":
                out.append(("Plan", f'{rec["insurer"]} {rec["plan_name"]}, plan year {rec["plan_year"]}'))
            elif kind == "members":
                out.append(("Household member", rec["name"]))
            elif kind == "accounts":
                out.append(("Payment account", rec["name"]))
            elif kind == "providers":
                out.append(("Provider", rec["name"]))
            elif kind == "visits":
                out.append(("Visit", f'{rec["description"]}, {rec["date"]}'))
            elif kind == "documents":
                label = {"eob": "EOB", "provider_bill": "Provider statement", "payment": "Payment",
                         "receipt": "Receipt"}[rec["type"]]
                amount = rec.get("patient_responsibility", rec.get("balance_due", rec.get("amount", rec.get("total"))))
                what = {"eob": "you owe", "provider_bill": "amount due", "payment": "paid", "receipt": "total"}
                out.append((label, f'{rec["date"]}, {what[rec["type"]]} {_money(amount)}'))
    return out


# --- the app ----------------------------------------------------------------------------------------------------

def create_demo_app(cookie_secure: bool = False, demos: Demos | None = None) -> FastAPI:
    demos = Demos() if demos is None else demos
    host = DemoHost(demos, cookie_secure)

    def context(request: Request) -> dict:
        demo = getattr(request.state, "demo", None) or demos.get(request.cookies.get(COOKIE))
        steps = demo.steps if demo else []
        return {"session": None, "csrf": demo.csrf if demo else "", "show_nav": demo is not None,
                "path_import": False, "landing_link": {"href": "/tour", "label": "Take the tour"},
                "demo": {"added": demo.added if demo else 0, "total": len(steps),
                         "next": min((demo.added if demo else 0) + 1, len(steps)),
                         "title": steps[demo.added - 1].title if demo and demo.added else ""}}

    templates = make_templates([], context)
    app = FastAPI(title="CareBack demo", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.demos = demos

    def set_cookie(response: Response, demo: Demo) -> None:
        response.set_cookie(COOKIE, demo.id, httponly=True, samesite="lax", secure=cookie_secure, path="/",
                            max_age=IDLE_SECONDS)

    @app.exception_handler(NoDemo)
    async def no_demo(request: Request, exc: NoDemo):
        return RedirectResponse("/tour", status_code=303)

    @app.exception_handler(StarletteHTTPException)
    async def not_here(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404 and request.method == "GET":
            return templates.TemplateResponse(request, "demo_missing.html", {}, status_code=404)
        return HTMLResponse(exc.detail if exc.status_code == 400 and isinstance(exc.detail, str)
                            else {403: "Forbidden"}.get(exc.status_code, "Error"), status_code=exc.status_code)

    @app.get("/tour", response_class=HTMLResponse)
    def tour_start(request: Request):
        demo = host.demos.get(request.cookies.get(COOKIE))
        return RedirectResponse(f"/tour/{(demo.added + 1) if demo and demo.added < len(demo.steps) else 1}",
                                status_code=303)

    @app.get("/tour/{n}", response_class=HTMLResponse)
    def tour(request: Request, n: int):
        demo = demos.get(request.cookies.get(COOKIE))
        fresh = demo is None
        if fresh:
            demo = demos.start()
        request.state.demo = demo
        steps = demo.steps
        if not 1 <= n <= len(steps):
            raise HTTPException(404)
        step = steps[n - 1]
        response = templates.TemplateResponse(request, "demo_tour.html", {
            "steps": steps, "n": n, "step": step, "papers": [paper(steps, d) for d in step.documents],
            "reads": reads(steps, step), "added": demo.added >= n,
            "uploaded": demo.added >= n or n in demo.uploaded,
            "restarted": fresh and n > 1 and COOKIE in request.cookies})
        if fresh:
            set_cookie(response, demo)
        return response

    @app.post("/tour/{n}/upload")
    def upload(request: Request, n: int, csrf_token: str = Form("")):
        """The step's documents arrive: the tour then shows what CareBack read, to confirm (as after an upload)."""
        demo = host.demo(request)
        host.check_form(request, {"csrf_token": csrf_token})
        if not 1 <= n <= len(demo.steps):
            raise HTTPException(404)
        demo.uploaded.add(n)
        return RedirectResponse(f"/tour/{n}#read", status_code=303)

    @app.post("/tour/{n}/add")
    def add(request: Request, n: int, csrf_token: str = Form("")):
        demo = host.demo(request)
        host.check_form(request, {"csrf_token": csrf_token})
        if not 1 <= n <= len(demo.steps):
            raise HTTPException(404)
        demo.add_through(n)
        return RedirectResponse(f"/tour/{n}#look", status_code=303)

    @app.post("/tour/restart")
    def restart(request: Request, csrf_token: str = Form("")):
        demo = demos.get(request.cookies.get(COOKIE))
        if demo is not None:
            host.check_form(request, {"csrf_token": csrf_token})
            demos.end(demo.id)
        response = RedirectResponse("/tour/1", status_code=303)
        response.delete_cookie(COOKIE, path="/")
        return response

    @app.get("/uploads")
    def uploads():
        return RedirectResponse("/tour", status_code=303)  # uploads need the real pipeline: the tour adds documents

    add_pages(app, templates, host)
    return app


# --- serving it under /demo -------------------------------------------------------------------------------------

_LINK = re.compile(rb'(\s(?:href|action|src|formaction)=")/(?!/|static/|demo/)')


class Prefixed:
    """Serve an app that thinks it is at the root under a prefix: strip the prefix from the request, and put it back
    on the links and form actions of its HTML, on redirects and on cookie paths."""

    def __init__(self, app, prefix: str = PREFIX):
        self.app, self.prefix = app, prefix
        self._prefix = prefix.encode()

    def _local(self, url: bytes) -> bytes:
        if url.startswith(b"/") and not url.startswith(b"//") and not url.startswith(self._prefix + b"/"):
            return self._prefix + url
        return url

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        if path.startswith(self.prefix):
            path = path[len(self.prefix):] or "/"
        scope = {**scope, "path": path, "raw_path": path.encode(), "root_path": ""}
        start: dict = {}
        body: list[bytes] = []

        async def wrapped(message):
            if message["type"] == "http.response.start":
                headers = []
                for name, value in message.get("headers", []):
                    if name.lower() == b"location":
                        value = self._local(value)
                    elif name.lower() == b"set-cookie":
                        value = re.sub(rb"(?i)path=/(;|$)", b"Path=" + self._prefix + rb"\1", value)
                    headers.append((name, value))
                start.update(message, headers=headers)
                if not any(n.lower() == b"content-type" and v.startswith(b"text/html") for n, v in headers):
                    passing = dict(start)  # a copy: send may hold on to the message after start is cleared
                    start.clear()  # the rest of this response passes through as it comes
                    await send(passing)
                return
            if not start:  # not HTML: passed through as it comes
                await send(message)
                return
            body.append(message.get("body", b""))
            if message.get("more_body"):
                return
            html = _LINK.sub(rb"\1" + self._prefix + b"/", b"".join(body))
            headers = [(n, v) for n, v in start["headers"] if n.lower() != b"content-length"]
            headers.append((b"content-length", str(len(html)).encode()))
            await send({**start, "headers": headers})
            await send({"type": "http.response.body", "body": html})

        await self.app(scope, receive, wrapped)


def mount_demo(app: FastAPI, cookie_secure: bool = False) -> FastAPI:
    """Serve the demo at /demo on an app (both Release 0 and Release 1)."""
    demo = create_demo_app(cookie_secure)
    app.mount(PREFIX, Prefixed(demo))
    return demo
