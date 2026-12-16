"""Release 0 app: the shared pages (web/pages.py) over the SQLite store in the data folder.

Single owner on their own laptop, bound to 127.0.0.1, no sign-in. Settings changes are written to
data/settings.json so the converter picks them up.
"""

import os
import secrets
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from mhs.config import ROOT, Config, load_config
from mhs.data.importer import FolderFiles
from mhs.data.settings_file import export_settings
from mhs.data.store import Store
from mhs.ingest.ocr import get_engine
from mhs.web.demo import mount_demo
from mhs.web.household.card_scan import CardHost, MemoryCards, mount_card_scan
from mhs.web.pages import WEB, add_pages, card_member_number, make_templates


class LocalHost:
    """PagesHost for Release 0."""

    path_import = True
    cookie_secure = False  # loopback http
    card_scan = True  # ING-11: cards are read on this computer, held in memory for the review only

    def __init__(self, config: Config):
        self.config = config
        self._store = Store(config.db_path)
        self._previews: dict[str, dict] = {}

    def store(self, request: Request) -> Store:
        return self._store

    def check_form(self, request: Request, form) -> None:
        pass  # loopback only, one owner

    def settings_saved(self, store: Store) -> None:
        export_settings(store, self.config.settings_file)

    def file_response(self, store: Store, doc: dict):
        path = self.config.documents_dir / doc["stored_file"]
        return FileResponse(path, filename=doc.get("file", path.name).split("/")[-1],
                            content_disposition_type="inline")

    def document_files(self, request: Request) -> FolderFiles:
        return FolderFiles(self.config.documents_dir)

    def save_preview(self, request: Request, preview: dict) -> str:
        token = secrets.token_urlsafe(16)
        self._previews = {token: preview}  # one owner, one preview at a time
        return token

    def load_preview(self, request: Request, token: str) -> dict | None:
        return self._previews.pop(token, None)

    def record_view(self, request: Request, kind: str, record_id: str, action: str = "view") -> None:
        pass  # one owner on their own laptop: no access log

    def reveal(self, request: Request, store: Store, value):
        return value

    def cards_for(self, request: Request, store: Store, plan_ids: list[str]) -> dict[str, list[dict]]:
        return {}

    def identifiers(self, request: Request, store: Store, visit) -> dict[str, str]:
        # No uploads or vault in Release 0: the account number is left blank; the member ID comes from a scanned
        # insurance card (ING-11), stored plain on this computer like the rest of the owner's data.
        number = card_member_number(store, visit)
        return {"member_number": number} if number else {}

    def default_import_path(self) -> str:
        candidates = sorted(self.config.data_dir.glob("ingest-*.json"))
        return str(candidates[-1]) if candidates else ""

    def resolve_import_path(self, text: str) -> Path:
        path = Path(text).expanduser()
        return path if path.is_absolute() else ROOT / path


def create_app(config: Config | None = None) -> FastAPI:
    config = config or load_config()
    app = FastAPI(title="CareBack", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
    # No sign-in here, so Home stays at "/" and the landing page (ADR-047) is only at /welcome.
    templates = make_templates([], lambda request: {"show_nav": True, "path_import": True,
                                                    "landing_link": {"href": "/", "label": "Open the app"}})

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(WEB / "static" / "favicon.ico", media_type="image/x-icon")

    host = LocalHost(config)
    mount_demo(app)  # ADR-064: the walkthrough at /demo, in memory, never in the data folder
    add_pages(app, templates, host)
    owner = SimpleNamespace(household_id="local", member_id="owner")
    ocr = get_engine(os.environ.get("MHS_OCR_ENGINE", "stub"))
    mount_card_scan(app, templates, CardHost(  # ING-11 (ADR-062): one owner, no vault, nothing kept
        member=lambda request: owner, check_csrf=lambda session, token: None,
        store=lambda household_id, actor=None: host._store, log=lambda *args: None,
        token=lambda household_id, kind, value: value, real=lambda household_id, value: value, cards=MemoryCards(),
        keep_images=lambda: False, collect_for=lambda household_id, member_id: True, ocr=lambda: ocr,
        saved=lambda: host.settings_saved(host._store), local=True))
    return app
