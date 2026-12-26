# Local development, CI and deployment

## Local setup (Ubuntu / Debian)

```bash
# Only if the tools are not already available:
sudo apt update
sudo apt install -y git python3 python3-venv

git clone https://github.com/believer-99/PGSweetPG.git
cd PGSweetPG
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. To stop the server, press Ctrl+C. On subsequent sessions use `cd PGSweetPG`, `git pull --ff-only`, `source .venv/bin/activate`, `python -m pip install -r requirements.txt`, then restart Uvicorn. If you have existing local changes, don't reset them; inspect `git status` first and commit or stash them before pulling. The repo targets Python 3.12; the frontend uses plain JavaScript and bundled Leaflet, so Node.js is not needed to run it. Use a local virtual environment rather than installing Python packages globally.

Confirm API and data loading:

```bash
curl -f http://127.0.0.1:8000/api/health
```

## Automated checks

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m playwright install --with-deps chromium  # on Linux, system dependency install may prompt for sudo
python tests/e2e/browser_smoke.py
# Optional, with Node installed:
node --check static/app.js
```

The real Chromium smoke runner starts and stops its own server, disables the external LLM and tile network requests, tests the desktop and mobile layout, query filtering, details, shortlist, feedback and data-mode switching, and writes screenshots to `.artifacts/`. A successful run tests Leaflet marker rendering with a network-independent basemap, not actual live tile service availability. To use an installed supported Chromium binary, set `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` to its executable path. The `PGSweetPG CI` workflow runs on pushes to `main`, pull requests and manual dispatch, with read-only repository permissions. Review workflow results at https://github.com/believer-99/PGSweetPG/actions. If it has not run automatically, select the workflow and click **Run workflow** for `main`. A committed workflow is not proof it ran successfully. See [validation results](VALIDATION.md) for the local checks completed on 26 December 2026.

## Vercel (personal, non-commercial MVP)

Vercel's FastAPI preset detects the root `main.py` exposing `app` and the runtime dependencies in `requirements.txt`. `.python-version` chooses 3.12; static assets and JSON datasets remain in the project. No frontend build pipeline, separate API host or database migrations are required for this MVP.

1. Sign in to https://vercel.com/new and import `https://github.com/believer-99/PGSweetPG` from your GitHub account. When granting the Vercel GitHub app access, scope it to this repository rather than all repositories if possible.
2. Choose your personal Hobby team (personal/noncommercial use only), name the project `pgsweetpg`, select root directory `.` and the automatically detected **FastAPI** preset. Leave build and output overrides unset.
3. Deploy initially without model credentials. The public deterministic parser is functional. To enable the private Gemini demo, follow the section below; do not enable unrestricted public model access.
4. Verify the assigned `.vercel.app` URL: check `/`, `/api/config` and `/api/health`, then run `python tests/e2e/browser_smoke.py https://YOUR-ACTUAL-PROJECT.vercel.app` from the dev environment. Check the visual map with live tiles in a regular browser as well. The API health endpoint reports data counts but does not verify the real availability of PGs.
5. Vercel can redeploy automatically when the connected repository changes. Monitor the Actions checks; a separate required-check/branch protection policy would be needed to enforce CI before merges. A first deployment is not proof of production readiness.

References: https://vercel.com/docs/frameworks/backend/fastapi ; https://vercel.com/docs/functions/runtimes/python ; https://vercel.com/docs/git ; https://vercel.com/docs/plans/hobby .

## Connect `pgsweetpg.ash99.dev`

After the default Vercel URL is confirmed:

1. In the Vercel project's Settings → Domains, add `pgsweetpg.ash99.dev`.
2. At the authoritative DNS provider for `ash99.dev`, create a CNAME with host/name `pgsweetpg` and **the exact target provided by Vercel for this project**. Do not guess a CNAME target; if Vercel requests a verification TXT, add that exact record too. Do not change the apex domain, unrelated records, MX records, or nameservers.
3. Wait for Vercel to report the domain configured and TLS ready. Confirm `https://pgsweetpg.ash99.dev/api/health` returns 200, the homepage loads, and the interactive workflow works.

Reference: https://vercel.com/docs/domains/working-with-domains/add-a-domain .

## Status and limitations

As of 26 December 2026 the GitHub repository is linked to the Vercel Hobby project `pgsweetpg` (production branch `main`). The first production deployment is READY at https://pgsweetpg.vercel.app; the initial UI/test commit and validation evidence are recorded in [VALIDATION.md](VALIDATION.md). Subsequent pushes can trigger Vercel builds.

On 27 December 2026, the user completed Cloudflare DNS configuration and Vercel reported the custom domain verified and no longer misconfigured. Vercel still observed Cloudflare proxy IPs. An initial HTTPS request returned Cloudflare 525 (SSL handshake failed); a TLS certificate was issued through Vercel with automatic renewal enabled, resolving the error. HTTPS GET requests to both https://pgsweetpg.ash99.dev/ and https://pgsweetpg.ash99.dev/api/health returned HTTP 200. The original project-specific recommended CNAME is `pgsweetpg` → `7d29fa650b780b19.vercel-dns-017.com`; for a direct connection to Vercel, DNS-only mode is recommended. Do not modify working DNS without checking requirements and current settings. No Cloudflare records were modified by the assistant.

A production LLM secret remains a separate setup step. Keep the open-data prospects and synthetic modes separate and maintain source attribution. The public demo is not an independently verified listing marketplace.

## Private Gemini demo

1. In Vercel Project → Settings → Environment Variables, add `GEMINI_API_KEY` (Production only, sensitive), `AI_ACCESS_CODE` (a private random value, 24+ characters, sensitive), and optionally `GEMINI_MODEL` (defaults to `gemini-3.1-flash-lite`; select one supported by your Google AI Studio key). Generate an access code locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep the code private. Never put secrets in a public repository.
2. Verify that the guarded implementation is deployed, then redeploy the latest production commit to apply environment changes.
3. Open the assistant and enter only the access code in its private unlock field. Send a preference query and confirm the provider label reports Gemini; test a second follow-up. Without the code, calls use local rules. Without a valid access code configured in Vercel, the provider is disabled.
4. Configure provider-side usage limits/quotas and billing alerts as appropriate; the application has a process-local request-rate and concurrency guard, **not** a distributed quota or guaranteed spending cap. Rotate the access code if leaked; do not publish it or enable the provider for anonymous users. A real API call is not covered by the mocked test suite.

The query text and non-coordinate preferences can be sent to Google Gemini when unlocked; the model never receives property inventory. The backend generates summaries from actual ranked records.

## Account storage

For the optional persistent account service, connect a free Supabase project, apply the SQL migration, configure authentication/redirect settings and redeploy. [Account setup and validation](ACCOUNTS.md) documents the steps. The deterministic guest search works even without Supabase.
