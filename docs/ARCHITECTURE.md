# Architecture

This describes CareBack as it runs today (Release 1). Decisions behind it are in [DECISIONS.md](DECISIONS.md); the main choices are summarized at the end.

## Overview

Data resides server-side (decision of Oct 15, 2026). A responsive web client talks to an **application tier**. The application tier owns identity, stores the originals and hands tokenized, scrubbed content to a **back-end tier** for extraction, matching and reconciliation. A separate **identity vault** holds the only map from tokens to identifiers.

```mermaid
flowchart LR
  Client["Responsive web client<br/>phone camera upload, desktop review"] -- TLS --> App
  subgraph Server
    App["Application tier<br/>auth + MFA, household tenancy,<br/>upload, tokenize, re-identify for display"]
    Vault[("Identity vault<br/>token map, per-household keys")]
    Orig[("Originals store<br/>unredacted files, hashed")]
    Queue[["Job queue"]]
    Back["Back-end tier workers<br/>OCR, scrub, classify, extract,<br/>match, reconcile (core/)"]
    DB[("Records database<br/>tokens only")]
    App <--> Vault
    App --> Orig
    App -- "scrubbed text + tokens" --> Queue --> Back
    Back <--> DB
    App <--> DB
  end
  Back -- "pseudonymized content only" --> AI["AI extraction service<br/>(outside, under a DPA)"]
```

### Components

| Component | Responsibility | Requirements |
| --- | --- | --- |
| Web client | Server-rendered, responsive pages (FastAPI + Jinja); camera capture through the browser file input; no client-side analytics | UX-01 to UX-06, UX-10, PRV-08 |
| Application tier | Sign-in with MFA; every query scoped to the member's household; upload; tokenize identifiers at ingest; re-identify only for the signed-in member's own pages; owner-edit protection | PRV-11, MAT-02, ING-01, PRV-01 to PRV-03, MAT-07 |
| Identity vault | Token ↔ identifier map, encrypted with per-household data keys from a key management service; encrypted backups with tested restore | PRV-01, PRV-06, PRV-07 |
| Originals store | Unredacted files as uploaded, never modified, SHA-256 recorded; reachable only through the application tier | ING-10, DSP-01 |
| Back-end tier | Workers fed by a queue: OCR, identifier scrubbing on text and images, classification, field and line extraction, duplicate detection, matching, reconciliation | ING-02 to ING-05, ING-07, PRV-04, PLT-04, MAT-05, MAT-06, REC-* |
| Core engine | `src/mhs/core/`: line-level reconciliation, the three money identities and the nine statuses, as pure functions over record dicts with money in integer cents; no database or web imports | REC-01 to REC-05, REC-07, REC-08, REC-11, REC-13, ALC-01, ALC-03, ALC-04 |
| Records database | Visits, claims, lines, allocations, payments, documents (extracted data), findings, owner-edit marks; tokens instead of identifiers | MAT-01, MAT-03, MAT-04, MAT-09 |

### Trust boundaries

| Boundary | What crosses it | Control |
| --- | --- | --- |
| Client → application tier | Uploads, member actions | TLS 1.2+, MFA session, CSRF protection |
| Application tier → back-end tier | Scrubbed text and images with tokens | PRV-04 scrubbing before enqueue; outbound capture tests (TC-PRV-01-1) |
| Back-end tier → AI service | Pseudonymized content only | PLT-04; data-processing agreement, no training on data (MVP ND-9) |
| Application tier ↔ identity vault | Token lookups for display and drafts | Separate service and keys; access logged |

### Code layout

Pure logic sits in `core/`; storage, ingest, the vault and the web layer wrap around it:

| Package | Holds |
| --- | --- |
| `core/` | Reconciliation, matching and identities, HSA and tax (pure) |
| `data/` | Repositories for the records database and owner-edit protection |
| `ingest/` | The upload pipeline (ADR-033): reading values (`values.py`), HSA and claims exports (`hsa.py`, `claims.py`), text from PDFs and photos (`text.py`; OCR in `ocr.py`, Tesseract locally) and identifier scrubbing (`scrub.py`, rules plus Presidio), all run in the application tier; classification and field extraction (`extract.py` layout rules, `ai.py` Claude for households that turned it on, ADR-034) and the queue worker (`worker.py`), run in the back-end tier. Routes and review pages in `web/household/intake.py`. Learning from corrections per layout (`learn.py`, worker side, ADR-051); the insurer connection's mapping and client (`fhir.py`, application tier, routes in `web/household/connect.py`, ADR-054) |
| `vault/` | Identity vault service, client, encrypted backup and restore; tokenize, normalize (PRV-03), re-identify |
| `web/` | The member pages (`web/pages.py`, `web/templates/`; dispute letters and call scripts in `web/letters.py`, drafted in the application tier and never stored, ADR-042), mounted by the application tier (`web/household/`: sign-in, sessions, uploads, `mhs-admin`) through a `PagesHost` (ADR-032) |

The adapters are in `data/` (`db.py`, `records.py`, `queue.py`, `objects.py`, `keys.py`, `migrate.py` with SQL in `data/migrations/`, and `household_store.py`, the store interface over a household's records, owner-edit marks and import log), the worker and the OCR interface in `ingest/`, and the stack's runtime settings and `mhs-stack` setup commands in `stack.py` (ADR-031).

A JSON importer remains as an admin path for migrating data and for test fixtures.

### Settled choices

| Choice | Decision |
| --- | --- |
| Hosting | Built and tested locally on Docker Compose; production on Google Cloud (ADR-030) |
| Records database and job queue | Postgres, JSONB records, Postgres-backed queue (ADR-027) |
| AI extraction | Claude API on scrubbed, tokenized content under a data-processing agreement (ADR-028) |
| Keys and recovery | Per-household data keys in the host's key management service; recovery through MFA account recovery (ADR-025) |
| Dates and identity | Real dates in the back-end tier; date shifting only for outside AI and analytics; originals and drafts only in the application tier (ADR-022) |
| OCR and scrubbing | PDF text layer first, then the host's OCR in the same account; Presidio on the server finds identifiers; images blanked from OCR word boxes; Tesseract locally (ADR-029) |

## Environments

What each container does, with diagrams of how they work together, is in [CONTAINERS.md](CONTAINERS.md). The same containers run in every environment. Only four adapters change, so the local stack runs offline (ADR-030).

| Adapter | Local (Docker Compose) | Staging and production (Google Cloud) |
| --- | --- | --- |
| Records database and job queue | `postgres` container | Cloud SQL for PostgreSQL |
| Object storage (originals, scrubbed images) | Local folder on a Docker volume | Cloud Storage, one bucket per environment (`MHS_OBJECT_STORE=gcs`, ADR-036) |
| Keys (ADR-025) | Key file on a Docker volume, same envelope-encryption code path | Cloud KMS, one key ring per environment, a data key per household (`MHS_KEYS=kms`, ADR-036) |
| OCR (ADR-029) | Tesseract in the image, run by the app tier (ADR-034) | Document AI Enterprise OCR (`MHS_OCR_ENGINE=documentai`, ADR-036) |

The Google Cloud adapters are built and tested against emulators and fakes (ADR-036); `docs/DEPLOYMENT.md` lists the services, identities and settings for staging.

| Environment | Runs | Data | Purpose |
| --- | --- | --- | --- |
| Local | `docker compose up`: `app` (application tier), `worker` (back-end tier), `postgres`, `vault` (identity vault service), plus the one-shot `setup` (secrets) and `migrate` jobs; in the test profile a `capture` proxy and the `tests` runner | Synthetic and sample data only; never the real `data/` folder | Daily development and the full automated suite |
| Staging | Separate Google Cloud project: Cloud Run services and jobs, Cloud SQL, Cloud Storage, Cloud KMS, Document AI | Synthetic data and the redacted scenario library only | Integration with the real cloud services, OCR accuracy runs, restore drills |
| Production | Separate Google Cloud project with the BAA accepted; customer-managed encryption keys; audit logging on | Members' real data | carebackhealth.com |

AI extraction (ADR-028) is the one outside service in every environment. Locally it is mocked by default, so tests stay offline and deterministic; a flag turns on real calls with synthetic documents.

Only the application tier publishes a port: locally 127.0.0.1:3063. Postgres, the vault and the worker sit on an internal Docker network with no route out. Each tier connects to Postgres as its own role, and household tables enforce isolation with row-level security (ADR-031).

