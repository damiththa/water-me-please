# 🪴 Water Me Please — TRMNL Plant Watering Plugin

A private TRMNL plugin that syncs your plant watering schedule from Airtable to your e-ink display, with optional one-press watering via a Flic button, Cloudflare Worker screen guard, and Alexa VoiceMonkey announcements.

## Architecture

```mermaid
flowchart LR
    Flic["🔘 Flic Button"] -->|POST + secret| Worker["☁️ Cloudflare Worker"]
    Worker -->|Check screen| TRMNL["🖥️ TRMNL Display"]
    Worker -->|Instant speech| Alexa["🔊 Alexa (VoiceMonkey)"]
    Worker -->|Dispatch| GHA["⚙️ GitHub Actions"]
    Cron["⏰ Twice-Daily Cron"] --> GHA
    GHA <-->|Read / Water| Airtable["📋 Airtable"]
    GHA -->|Commit photos| Assets["🖼️ GitHub Assets"]
    GHA -->|Push payload| TRMNL
    GHA -->|Done speech| Alexa
```

## Features

- 🌿 **Pulls plant data** from Airtable (due today or overdue plants only)
- 🕒 **Timezone-aware dates**: Uses `TIMEZONE` (default `America/New_York`) so evening runs in GitHub Actions (UTC) don't roll over to tomorrow
- 📸 **Smart image priority**: Uses your uploaded Airtable photo first, falls back to Wikipedia (with proper `User-Agent` and URL-encoded titles), then a 🪴 emoji
- 🖼️ **Commit-before-send assets**: GitHub Actions commits & pushes new/updated `assets/*.jpg` to the active branch (`dev` or `main`) before sending the payload to TRMNL
- 📐 **Adaptive layout** (sorted oldest due date first, up to 8 plants, 20-character name limit):
  - `0 plants` → Cheerful "All Hydrated!" full-screen message
  - `1–4 plants` → Spacious landscape grid
  - `5–8 plants` → Compact 4-column grid
- 🔘 **Instant Flic button watering** via Cloudflare Worker:
  - Enforces `POST`-only requests protected by a shared secret (`FLIC_WEBHOOK_SECRET`)
  - Checks the active TRMNL screen in ~100ms before dispatching GitHub Actions
  - Announces instant status and rotating completion messages on Alexa via VoiceMonkey v3
  - Passes `screen_verified: true` to GitHub Actions to avoid double screen-check race conditions
- 🚨 **Fail-loudly CI**: Exits non-zero on Airtable or TRMNL webhook failures (with HTTP status/body logging and a 15s timeout)

## Setup

### 1. Clone the repo & install dependencies

```bash
git clone https://github.com/damiththa/water-me-please.git
cd water-me-please
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure local credentials

```bash
cp .env.example .env
```

Fill in `.env` with:
- `AIRTABLE_API_KEY` — from [airtable.com/create/tokens](https://airtable.com/create/tokens)
- `AIRTABLE_BASE_ID` — starts with `app`
- `AIRTABLE_TABLE_NAME` — e.g. `HousePlants` or your dev table name
- `TRMNL_WEBHOOK_URL` — from your TRMNL Private Plugin dashboard
- *(Optional)* `TRMNL_DEVICE_API_KEY`, `TRMNL_PLUGIN_ID`, `VOICEMONKEY_TOKEN`, `VOICEMONKEY_DEVICE`, `TIMEZONE`

### 3. Set up GitHub Environments (Automation)

This project separates **Development** (`dev` branch / TRMNL Black) and **Production** (`main` branch / TRMNL Grey) using **GitHub Environments**:
1. Go to **Settings → Environments** in your repo and create `Development` and `Production`.
2. Add environment secrets (`AIRTABLE_*`, `TRMNL_WEBHOOK_URL`, `TRMNL_DEVICE_API_KEY`, `TRMNL_PLUGIN_ID`, `VOICEMONKEY_TOKEN`, `VOICEMONKEY_DEVICE`, `FLIC_WEBHOOK_SECRET`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and `PAT_GITHUB` for worker dispatches).
3. GitHub Actions automatically routes `sync.yml` and `deploy-worker.yml` to the matching environment and Cloudflare Worker (`water-me-please-dev` vs. `water-me-please`).

### 4. Set up your Airtable table

| Column | Type | Notes |
|---|---|---|
| `Plant Name` | Single line text | |
| `Last Watered` | Date | `YYYY-MM-DD` |
| `Next Watering Date` | Date | `YYYY-MM-DD` (Calculated by script) |
| `Frequency` | Single line text | e.g. `"7 days"`, `"2 weeks"` |
| `Watered ?` | Checkbox | Check this to reset the cycle |
| `Watered Date Hidden` | Last Modified Time | Scoped to `Watered ?` column (converted from UTC to `TIMEZONE`) |
| `Plant Pic` / `Plant pic` | Attachment | Optional |

### 5. Add the template to TRMNL

Copy the contents of `template.html` into your TRMNL Private Plugin editor and save.

### 6. Run the sync locally

```bash
source venv/bin/activate
python sync.py
```

For two-step CI runs (commit assets before sending the webhook):
```bash
python sync.py --prepare-only /tmp/trmnl_payload.json
python sync.py --send-payload /tmp/trmnl_payload.json
```

### 7. Connect your Flic button

See [`docs/ifttt_setup.md`](docs/ifttt_setup.md) to point your Flic app (recommended) or IFTTT webhook at the Cloudflare Worker proxy endpoints.

## Files

| File | Purpose |
|---|---|
| `sync.py` | Main script — fetches Airtable data, handles Flic/maintenance updates, downloads assets, and posts to TRMNL |
| `template.html` | Liquid template for the TRMNL e-ink display |
| `worker/index.js` | Cloudflare Worker proxy — verifies TRMNL active screen, speaks via VoiceMonkey, dispatches GitHub Actions |
| `worker/wrangler.toml` | Cloudflare Worker configuration (`production` and `dev` environments) |
| `.github/workflows/sync.yml` | Scheduled & Flic-triggered sync workflow (prepares payload, commits assets, then posts to TRMNL) |
| `.github/workflows/deploy-worker.yml` | Deploys the Cloudflare Worker on push to `dev` or `main` |
| `docs/ifttt_setup.md` | Guide for connecting Flic buttons / IFTTT to the Cloudflare Worker endpoints |
| `mocks/` | HTML layout previews for TRMNL display states |
| `.env.example` | Template for local environment variables |
| `requirements.txt` | Python dependencies |
