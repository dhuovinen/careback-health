# CareBack

**Check every bill. Fix what’s wrong. Pay only what you owe.**

CareBack is an open-source, no-cost community service that helps individuals and households reconcile their medical bills, insurance Explanations of Benefits (EOBs), and payments—including HSA/FSA accounts—to catch potential billing discrepancies and pay efficiently for care.

> [!NOTE]
> CareBack is free, MIT-licensed, and built for individuals and households—with no fee, no cut of anything you recover, no advertising, and no third-party tracking. Code, package, and CLI identifiers use the internal code name `mhs`.

---

## Why CareBack Exists

Every doctor's visit leaves three separate records:

1. **The provider's bill or statement** (what the clinic or hospital asks you to pay)
2. **The insurer's EOB** (what your plan allowed, paid, and says you owe)
3. **Your payment record** (what you actually paid—often at the front desk or from an HSA card before the EOB ever arrived)

They arrive weeks apart, in different formats, and nobody reconciles the three against each other. When a provider forgets to apply a network discount, applies a wrong copay, bills after a deductible is met, or fails to credit an earlier payment, the household is left as the first line of defense without the billing experts insurers have.

CareBack puts all three records side by side for every visit, checks that the math holds, shows its evidence when something doesn't line up, and helps you raise it.

---

## What CareBack Does

### 1. Reconcile Every Visit
- **Three-way matching & money checks:** Matches provider bills, insurer EOBs (including corrected/appealed EOB versions and secondary insurance), and HSA/FSA/card payments line by line and across provider relationships.
- **Clear visit statuses & evidence:** Verifies three core money identities (within a `$1.00` tolerance) and gives each visit a plain status—flagging potential discrepancies with exact dollar amounts and source documents rather than vague summaries.
- **Whole-household & provider views:** Tracks family and per-member deductible and out-of-pocket progress across the plan year, plus a running financial ledger per provider.

### 2. Catch Discrepancies & Cost-Sharing Errors
- Detects missed network adjustments, balance billing, duplicate charges, billed-vs-EOB mismatches, uncredited or overpaid HSA/card payments, refunds returned to the wrong account, and repeated services coded differently over time.
- Checks claims against your plan's deductible, coinsurance, and copays—and can infer plan terms directly from your household's own EOBs for you to confirm.
- Tracks whether closed findings were a real problem or wrong against a false-positive target (`<= 5%`).

### 3. Back You Up on Disputes
- Organizes open issues into **dispute cases** with evidence snapshots, follow-up deadlines (such as No Surprises Act and appeal windows), and a dated contact log.
- Drafts itemized-bill, billing-correction, refund, and appeal letters on demand in the application tier using your visit records and insurance card contacts. **You stay in charge:** letters are never stored or sent by CareBack.

### 4. Plan Ahead Before You Book
- Estimates what you are likely to owe for an upcoming visit based on your current deductible and out-of-pocket accumulators.
- Compares insurance vs. self-pay pricing and provides a call checklist of questions for the provider and insurer.

### 5. HSA & Tax Organization
- Flags likely HSA/FSA-qualified expenses, keeps a receipt vault, tracks annual IRS contribution limits, and compiles a year-end summary—always presented as possibilities with clear disclaimers, never tax or legal advice.

### 6. Flexible Document Intake
- Upload provider statements, itemized bills, and EOBs (PDF or phone photos), HSA/FSA exports (`CSV`, `XLS`, `XLSX`), insurer claims exports (`CSV`), or scan the front and back of an insurance card to populate plan details and claims contacts.
- Forward bills and EOBs by email to a private per-household address (`mhs-mail` in the compose stack), connect to supported Patient Access FHIR APIs, or import validated JSON batches.
- Review and confirm extracted fields before they enter reconciliation; in-app edits are preserved across re-imports.

---

## Privacy & Security by Design

CareBack is designed around minimizing exposure of sensitive health and identity data:

- **Application-tier scrubbing & identity vault:** Uploaded PDFs and photos are read (text layer or OCR) and scrubbed of names, member IDs, account numbers, SSNs, phone numbers, and addresses in the application tier before anything reaches the worker queue. Identifiers are replaced with opaque tokens mapped only inside an isolated **identity vault** service.
- **Date shifting for optional AI extraction:** AI reading (Claude) is off by default. When enabled per household, only pseudonymized text is sent, with dates shifted by a per-person random offset and shifted back on the response.
- **Envelope encryption & tenant isolation:** Originals, card images, and vault entries are encrypted with AES-256-GCM using per-household data keys wrapped by a key-encryption key (local key file or Cloud KMS). PostgreSQL Row-Level Security (RLS) isolates every household table across separate least-privilege roles (`mhs_app`, `mhs_worker`, `mhs_vault`).
- **Authentication & browser hardening:** Argon2id password hashing, TOTP MFA with single-use recovery codes, optional Google/Microsoft/Apple OIDC sign-in, strict same-origin Content Security Policy (`default-src 'none'`, self-hosted fonts/scripts/styles, no third-party analytics or pixels), and CSRF protection.
- **Data portability & deletion:** Export all records, originals, and vault identifiers as a re-importable ZIP, or delete your account and all household data at any time.

---

## Architecture & Tech Stack

CareBack ships in two configurations:

- **Release 0 (`uv run mhs`)**: Single-user local FastAPI + SQLite web app bound to `127.0.0.1:3062`. Nothing leaves your machine.
- **Release 1 (`docker compose up --build`)**: Multi-tier household stack (FastAPI application tier, PostgreSQL 17 with RLS, isolated identity vault, background extraction worker, and local SMTP receiver) with Tesseract OCR / Google Document AI, Microsoft Presidio (`en_core_web_md`), and optional Claude extraction.

**Core stack:** Python 3.12 (`uv`), FastAPI, Jinja2, PostgreSQL 17 / SQLite, `cryptography`, `argon2-cffi`, `pypdf`, `pypdfium2`, `pillow` / `pillow-heif`, `presidio-analyzer`, Tesseract OCR, Anthropic SDK, Playwright (layout tests).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for tier boundaries and data flow diagrams.

---

## Quick Start

All sample data in [`samples/`](samples/) is synthetic.

### Option A: Local Single-User App (Release 0)

Requires Python 3.12 and [`uv`](https://docs.astral.sh/uv/).

```bash
uv run mhs
```

Open `http://127.0.0.1:3062`, go to **Import**, and load [`samples/example-ingest.json`](samples/example-ingest.json) (or [`samples/household-ingest.json`](samples/household-ingest.json) / [`samples/tax-ingest.json`](samples/tax-ingest.json)).

### Option B: Multi-Tier Household Stack (Release 1 via Docker Compose)

Requires Docker and Docker Compose.

```bash
docker compose up --build -d
```

Initialize a synthetic demo household (`demo@example.com`):

```bash
docker compose exec app mhs-admin demo-setup
```

Open the printed enrolment link at `http://127.0.0.1:3063` to scan the authenticator QR code, sign in, and walk through [`docs/DEMO.md`](docs/DEMO.md) using the synthetic files in [`samples/demo/`](samples/demo/).

### Running Tests

```bash
# Unit & local tests (Postgres tests spin up a throwaway container when Docker is available)
uv run pytest

# Full Release 1 stack suite (app, worker, vault, Postgres, mail, and capture proxy)
docker compose --profile test run --rm tests
```

---

## Documentation

| Document | Topic |
| --- | --- |
| [docs/VISION.md](docs/VISION.md) | Problem statement, product principles, and success criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Release 0 and Release 1 system architecture and trust boundaries |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Release phases and scope |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records (ADRs) |
| [docs/DEMO.md](docs/DEMO.md) | 10-minute synthetic walkthrough on the Compose stack |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy, user scenarios, and accuracy benchmarks |
| [docs/UI_GUIDE.md](docs/UI_GUIDE.md) | Design tokens, typography, and findings language standards |
| [schema/mhs-ingest.schema.json](schema/mhs-ingest.schema.json) | JSON Schema for ingest batches |

Some documents named in the code and ADRs (`GCP_SETUP.md`, `OWNER_SETUP.md`, `SETUP.md`, `USER_TEST_GUIDE.md` and the go-to-market material under `docs/gtm/`) are the maintainer's runbooks for the hosted service at carebackhealth.com and are kept private. The `tools/gcp/` scripts are included and print every command with `--dry-run`.

---

## Where It’s Going & How to Help

CareBack's goal isn't to profit from medical billing confusion—it's to solve it for everyone, at no cost.

- **Developers:** Contributions are welcome across document extraction accuracy, statement/EOB layout support, visit matching, and future integrations with open personal-agent standards (such as A2A and MCP) so members can authorize their own AI assistant to act on CareBack's findings.
- **Nonprofits & patient advocates:** If your organization helps households navigate medical costs and wants to partner on bringing CareBack to the people you serve, we'd love to collaborate.

---

## Disclaimer & License

CareBack provides informational tools to help organize records and spot potential billing discrepancies. It does not provide medical, insurance, legal, financial, or tax advice.

Licensed under the [MIT License](LICENSE).
