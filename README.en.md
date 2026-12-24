# Rinde

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/MerAtim/Rinde/badge)](https://scorecard.dev/viewer/?uri=github.com/MerAtim/Rinde)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/18496/badge)](https://www.bestpractices.dev/projects/18496)

[Español](README.md) · **English**

A personal finance web app for Argentina and Latin America. It answers one question: does my salary last the month? ("¿me rinde el sueldo?", hence the name).

This is a short overview. The [Spanish README](README.md) is the complete, authoritative version, with every feature, the measured quality figures and the setup details. The rest of the documentation (architecture decision records, threat model, roadmap, runbooks) is written in Spanish. The code, identifiers and file names are in English, and the app itself is bilingual.

## Try it

**https://rinde.meratim.workers.dev**: on the sign in screen, "Try the demo" opens a private account with three months of made up data, no sign up needed. It deletes itself after two hours.

The API runs on a free plan that sleeps without traffic: on the first visit in a while, the screen says the server is waking up, which can take about a minute.

![Demo dashboard: net worth today, its evolution, and each month's income and expenses](docs/capturas/dashboard.png)

## What it does

* **Accounts** in cash, bank, credit card, digital wallet or crypto wallet, each in its own currency (Argentine pesos, US dollars or Bitcoin).
* **Income, expenses and transfers** between your own accounts. A transfer is neither an expense nor income; across currencies it keeps both amounts, so the real rate is the one you got.
* **Dollar exchange rates** as Argentina actually uses them: official, MEP, CCL, blue, card and crypto, each with its source and date. If a source fails, the next one answers, never with a different kind of dollar. Bitcoin prices come from Kraken with Bitstamp as fallback.
* **Dashboard** with net worth and monthly income and expenses in your reference currency. Each amount is converted with the rate of its own day, and what cannot be converted is shown apart instead of guessed. Monthly figures can also be shown adjusted for inflation with the official INDEC price index.
* **Installment purchases and recurring transactions** (rent, salary, subscriptions) that post themselves when due. Installments split to the exact cent.
* **Monthly budgets** per category, with alerts at 80 % and 100 % of the limit.
* **Imports** from any bank CSV (you map the columns) and from Banco Macro PDF statements, with a preview, duplicate detection and category rules. A PDF is only accepted if its lines add up to the statement's balances, and it is parsed in an isolated process with memory, CPU and time limits.
* **Security:** username, password and recovery code; optional two step verification with an authenticator app, its secret encrypted with AES-256-GCM; a security event log with OWASP names and hourly alerts.
* **Your data:** download everything Rinde stores about you as JSON, or delete your account and all its rows at once, as Argentine privacy law (Law 25.326) requires.
* **Installable app** (PWA) in Spanish and English, with dark and light themes. Financial data is never cached on the device.

## Architecture

A modular monolith with FastAPI: one deployment, with modules that talk to each other as if they were services. Each module has four layers (`domain`, `application`, `infrastructure`, `api`); the domain is plain Python and does not import FastAPI, SQLAlchemy, Pydantic or httpx. import-linter enforces the dependency rule on every change.

```mermaid
flowchart LR
  browser["Browser"] --> worker["Cloudflare Worker<br/>frontend and /api proxy"]
  worker --> api["Render<br/>FastAPI in Docker"]
  api --> db[("Neon<br/>PostgreSQL 18")]
  api --> sources["Public sources<br/>dollar, Bitcoin, INDEC CPI"]
```

**Money** is never a `float`: `Decimal` in Python, `NUMERIC` in PostgreSQL and strings in JSON. The frontend does no arithmetic on amounts, it only formats them. Conversions are computed at query time with each day's immutable rate, and each one reports the rate, dollar type, source and date it used.

## Quality and security

* Backend and frontend unit, API and integration tests run on every change, with coverage enforced in CI, plus end to end tests in a real browser against the production build, in both languages.
* Every screen passes axe-core against WCAG 2.2 A and AA, in both themes, on mobile and desktop.
* Performance budgets: the dashboard API under 300 ms at p95 with 50,000 transactions, and Lighthouse limits on the sign in page over slow 4G. CI fails if one is exceeded.
* Property based tests with Hypothesis feed random files to the CSV and PDF importers.
* Coverage guided fuzzing with Atheris runs hundreds of thousands of inputs against each importer on every change to them and weekly.
* CodeQL, dependency audits, Trivy image scanning, gitleaks and OpenSSF Scorecard. The deployed image is signed with Sigstore, with SLSA provenance and a CycloneDX SBOM, and CD verifies the signature before migrating.
* OpenSSF Best Practices passing badge, with a public justification for each criterion.
* Daily encrypted database backups, each restored into an empty database before being kept.
* Numbered releases (SemVer) computed from the commits by release-please, each with its [changelog](CHANGELOG.md) entry and a Sigstore signed source archive.
* A STRIDE [threat model](docs/modelo-de-amenazas.md) with accepted risks and what would close them.
* 49 [architecture decision records](docs/adr/README.md), each with its alternatives and trade-offs.

Vulnerabilities are reported privately, as explained in [SECURITY.md](SECURITY.md).

## Stack

* **Backend:** Python 3.15, FastAPI, SQLAlchemy 2 (imperative mapping), Alembic, Pydantic v2, PostgreSQL 18, uv.
* **Frontend:** React 19, TypeScript, Vite, TanStack Query, React Aria, Chart.js, react-i18next.
* **Infrastructure:** Docker Compose and GitHub Actions; in production, Cloudflare Workers, Render and Neon, all on free plans.

## Running it

Requires Docker.

```bash
cp .env.example .env   # fill in POSTGRES_PASSWORD, POSTGRES_API_PASSWORD and RINDE_TWO_FACTOR_KEY
docker compose up --build
```

`RINDE_TWO_FACTOR_KEY` can be generated with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. The app is served at http://localhost:8080. Development commands are listed in the [Spanish README](README.md#desarrollo).

## Contributing

Issues and pull requests are welcome. The contribution guide, including the test policy, is in Spanish: [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE).
