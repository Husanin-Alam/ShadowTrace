# ShadowTrace — Requirements Document

**Version:** 1.1 (Finalized — supervisor review incorporated)
**Date:** 2026-11-22
**Project:** ShadowTrace — An External Tool for Discovering Hidden and Undocumented API Endpoints in Web Applications
**Team:** Asim Rashid (231016535), Husnain Alam (231016905), M. Wasim (231009442)
**Supervisor:** Sir Aftab

**Revision history:** v1.0 (2026-11-22) initial draft · v1.1 (2026-11-22)
finalized after review: pinned prance + no remote `$ref` fetching,
configurable limited version set, redirect validation, private/reserved
address protection, explicit local testing mode.

---

## 1. Introduction

ShadowTrace is a Python command-line tool for authorized security testing. It
discovers *possible* hidden or undocumented API endpoints of a web application
using only the information visible to an outside tester: public web pages,
public JavaScript files, and a public OpenAPI/Swagger specification if one
exists.

The tool is a **candidate finder, not an attack tool**. Every finding is a
suggestion for a human to review by hand. Confidence scores are prioritization
aids, **not** vulnerability ratings.

## 2. Scope

### 2.1 In scope

- Crawling allowed pages of the same website (single target per scan).
- Scanning public JavaScript files for API-like path patterns.
- Generating a **limited, configurable** set of version-based candidates
  (default `/v1/` ↔ `/v2/`, both directions; small CLI-configurable range).
- Discovering and reading a public OpenAPI/Swagger specification.
- Verifying candidates with safe, read-only HTTP requests (GET, HEAD, OPTIONS)
  against a learned "not found" baseline.
- Comparing findings with documentation, merging duplicates, scoring
  confidence, and producing JSON + human-readable reports.
- Measuring detection rate, false positives, duplicates, request count,
  scan time on a controlled Flask test application.
- Optional extended testing on local applications such as VAmPI or OWASP crAPI.

### 2.2 Out of scope (explicitly excluded)

- Testing any system without clear permission or outside the agreed scope.
- Exploitation, requests that change data, full API fuzzing, **wordlists or
  brute forcing of any kind**.
- POST, PUT, PATCH, DELETE — never sent by the tool.
- Mobile application testing; GraphQL/SOAP/gRPC-specific discovery.
- Testing with several logged-in user roles (no authentication support).
- Any need for internal source code, private traffic, or special infrastructure.
- JavaScript-rendered (SPA) crawling with a headless browser — static crawling
  only (Requests + BeautifulSoup), no Playwright/Selenium in version 1.
- Automatically fetching remote/external `$ref` references from OpenAPI specs.

## 3. Definitions

| Term | Meaning |
|---|---|
| **Endpoint** | An API path such as `/api/v2/users` discovered in JS, HTML, or a spec. |
| **Candidate** | An endpoint that will be verified over HTTP (original or a version variation). |
| **Finding** | A verified candidate with evidence, documentation status, and confidence score. |
| **Baseline** | The fingerprint of the target's "not found" response (status, content type, body similarity). |
| **Decoy** | A fake response in the test app designed to fool simple scanners (e.g. catch-all 200). |
| **Ground truth** | The known, correct list of endpoints in the controlled test app. |
| **SSRF guard** | Refusing to send requests to private/loopback/reserved IP addresses when scanning external targets. |
| **Local testing mode** | Explicit CLI mode that permits localhost targets (our own Flask test app). |

## 4. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR1 | The tool shall accept a target URL and scan settings (depth, delay, timeout, versions, output path) from the command line. | High |
| FR2 | The tool shall crawl pages of the same website up to a configurable depth and stay within the same origin as the target. | High |
| FR3 | The tool shall collect URLs of public JavaScript files from crawled pages and fetch their contents within scope. | High |
| FR4 | The tool shall extract API-like paths from JavaScript source text using regular-expression patterns (absolute paths, quoted strings, fetch/axios/ajax URLs, template literals). | High |
| FR5 | The tool shall generate a **limited, configurable** set of version-based candidates from each discovered path (default: swap `/v1/` ↔ `/v2/`; CLI-selectable small range; never wordlists). | High |
| FR6 | The tool shall probe a fixed list of common OpenAPI/Swagger locations (e.g. `/swagger.json`, `/openapi.json`, `/api-docs`, `/swagger/v1/swagger.json`) and fetch the spec if present. | High |
| FR7 | The tool shall verify each candidate using only GET, HEAD, or OPTIONS requests, with timeouts, a configurable delay between requests, and a bounded total request count. | High |
| FR8 | The tool shall learn the target's "not found" fingerprint by requesting several random non-existent paths, then reject candidates whose responses closely match that fingerprint and mark borderline ones as *uncertain*. | High |
| FR9 | When a specification is available, the tool shall compare findings against documented paths and label each finding *documented*, *undocumented*, or *spec unavailable*. | High |
| FR10 | The tool shall merge duplicate and equivalent findings (trailing slashes, query strings, equivalent version variants). | High |
| FR11 | The tool shall assign each finding an explainable confidence score: a small weighted rule set, with every contributing reason listed in the report. | High |
| FR12 | The tool shall write a machine-readable JSON report and a human-readable report (Markdown + console summary); every finding records its source, evidence (HTTP status, content type, body excerpt), verification result, documentation status, and confidence score. | High |
| FR13 | The tool shall calculate evaluation metrics for each scan: detection rate, false-positive count/rate, remaining duplicates, total requests sent, and scan time. | High |
| FR14 | The team shall build a controlled Flask test application containing known endpoints (documented and hidden) and decoy responses, to serve as the measurement target. | High |
| FR15 | The tool shall require an explicit `--i-am-authorized` flag for any non-localhost target, and print the effective scope at the start of every scan. | High |
| FR16 | **Redirect validation:** every redirect destination shall be validated against the same rules (origin, scope, address policy) before it is followed; redirects to off-scope or disallowed addresses shall not be followed and shall be recorded in the scan log. | High |
| FR17 | **SSRF guard:** when scanning an external target, the tool shall resolve the host and refuse to send requests if it maps to a private, loopback, link-local, or otherwise reserved address (using Python's standard `ipaddress` module). | High |
| FR18 | **Local testing mode:** an explicit `--local` flag shall allow scanning localhost/127.0.0.1 targets without `--i-am-authorized`; this mode is intended only for the team's own controlled Flask test application. | High |

## 5. Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR1 | **Safety:** all HTTP traffic passes through one centralized client that enforces: same-origin scope; GET/HEAD/OPTIONS only; timeouts and rate limits; redirect destination validation (FR16); private/reserved address protection for external targets (FR17). |
| NFR2 | **Politeness:** configurable per-request delay (default 0.5 s), per-request timeout (default 10 s), and a maximum request budget per scan. |
| NFR3 | **Explainability:** every kept / rejected / uncertain decision must carry a human-readable reason in the report. No hidden logic. |
| NFR4 | **Reliability:** the tool must not crash on network errors, malformed HTML/JS, missing spec, or unexpected status codes; errors are logged and the scan continues. |
| NFR5 | **Maintainability:** one module per pipeline stage, type hints, docstrings, and automated tests for every module; three team members can work on separate modules without merge conflicts. |
| NFR6 | **Lightweight:** no database and no heavy infrastructure; results stored as JSON files. Runs comfortably on a normal laptop. |
| NFR7 | **Usability:** a beginner can install (venv + `requirements.txt`) and run the tool from the README alone; CLI output is clear. |
| NFR8 | **Ethical clarity:** README and CLI carry an "authorized testing only" notice; reports state that findings are candidates for manual review, not proof of vulnerability. |
| NFR9 | **Portability:** runs on Linux and Windows with Python 3.10+. |
| NFR10 | **Reproducible dependencies:** third-party packages are pinned in `requirements.txt` (prance pinned exactly, e.g. `prance==26.7.19.0`). |

## 6. Approved Design Decisions

These points were clarified during planning and confirmed by supervisor review:

| # | Decision | Choice |
|---|---|---|
| D1 | OpenAPI parser | **prance**, pinned exactly (`prance==26.7.19.0`); JSON **and** YAML specs tested; external/`$ref` resolution over the network **disabled**. Implementation note: prance's own format parser loads the spec (JSON + YAML); its validation backends are deliberately not bundled — validation is unnecessary for reading `paths` and skipping it guarantees zero `$ref` resolution. |
| D2 | JavaScript rendering | **Static crawling only** (Requests + BeautifulSoup); no Playwright/Selenium in version 1. |
| D3 | Version variation rules | **Limited + configurable**: default swaps `/v1/` ↔ `/v2/` (both directions); small range selectable via CLI (`--versions`); capped; wordlists/brute force forbidden. |
| D4 | Authorization gate | **`--i-am-authorized`** required for external targets; scope printed every run. |
| D5 | Redirect handling | Centralized client validates every redirect destination before following (FR16). |
| D6 | Address policy | External targets that resolve to private/loopback/link-local/reserved addresses are refused (FR17); explicit **`--local`** mode permits our own Flask test app (FR18). |

## 7. Default Configuration Values

| Setting | Default | Notes |
|---|---|---|
| Crawl depth | 2 | Configurable via CLI. |
| Request delay | 0.5 s | Politeness delay between requests. |
| Request timeout | 10 s | Per-request. |
| Baseline probes | 5 random paths | Used to learn the 404 fingerprint. |
| Baseline similarity threshold | 0.90 | Above this → reject; 0.75–0.90 → uncertain. |
| Version variations | v1 ↔ v2 | Both directions; CLI-selectable small range, hard cap. |
| Max requests per scan | 500 (initial cap) | Safety budget; configurable. |
| Reports | JSON + Markdown + console | Written to `reports/`. |
| Dependency pins | `prance==26.7.19.0` | Others pinned at M0 setup (requests, beautifulsoup4, flask, pytest). |

## 8. Traceability to Proposal

- Objectives 1 → FR2, FR3, FR4, FR5, FR6
- Objectives 2 → FR7, FR8
- Objectives 3 → FR9, FR10
- Objectives 4 → FR11, FR12, FR13
- Expected Outcome 2 → FR14
- Scope exclusions → §2.2 of this document
- Security rules (project security policy) → NFR1, NFR2, FR15, FR16, FR17, FR18
- Supervisor review points → D1, D3, D5, D6, FR16, FR17, FR18, NFR10
