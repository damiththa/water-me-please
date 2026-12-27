# Flic Button & IFTTT Integration Guide

This guide connects your physical **Flic Button** to your **TRMNL Plant Dashboard (`water-me-please`)** via the **Cloudflare Worker proxy**.

All secrets (GitHub PAT, TRMNL device key, VoiceMonkey token) live in Cloudflare Worker secrets—so your Flic app or IFTTT only needs to send a `POST` request with your shared `FLIC_WEBHOOK_SECRET` (no GitHub PAT or JSON body required).

> **Security:** The workers only accept `POST` requests (`GET` returns `405 Method Not Allowed`) and validate `FLIC_WEBHOOK_SECRET` via either the `X-Flic-Secret` header or the `?key=` query parameter (missing or invalid secret returns `401 Unauthorized`).

---

## Worker Endpoints

| Environment | Device | URL |
|---|---|---|
| **PROD** | TRMNL Grey | `https://water-me-please.damiththa.workers.dev` |
| **DEV** | TRMNL Black | `https://water-me-please-dev.damiththa.workers.dev` |

---

## Option 1: Direct Flic App "Internet Request" (Recommended)

Calling Cloudflare directly from the Flic app is faster and avoids IFTTT as an extra point of failure.

1. Open the **Flic app** on your phone.
2. Tap your **PROD** (or **DEV**) Flic button.
3. Under **Click**, tap **Add Action** → **Internet Request** (under Tools / Web).
4. Configure (pick **either** query parameter or header for `FLIC_WEBHOOK_SECRET`):
   - **URL (query param option):** `https://water-me-please.damiththa.workers.dev?key=<FLIC_WEBHOOK_SECRET>` *(use `-dev` for DEV)*
   - **OR Header option:** keep URL as `https://water-me-please.damiththa.workers.dev` and add header `X-Flic-Secret: <FLIC_WEBHOOK_SECRET>`
   - **Method:** `POST`
   - **Body:** *(leave empty)*
5. Save the action.

---

## Option 2: IFTTT Webhook

> **Note:** IFTTT Webhooks requires a paid **IFTTT Pro** plan. If you are on **IFTTT Free**, use **Option 1 (Direct Flic App → Internet Request)** above instead—it's free, faster, and removes IFTTT as an extra point of failure.

1. Log into **[IFTTT](https://ifttt.com/)** and create a new Applet.
2. **If This (Trigger):** Select **Flic** → choose your button → **Click** (or Single Press).
3. **Then That (Action):** Select **Webhooks** → **Make a web request**:
   - **URL:** `https://water-me-please.damiththa.workers.dev?key=<FLIC_WEBHOOK_SECRET>` *(use `-dev` for DEV; or keep the base URL and pass header `X-Flic-Secret: <FLIC_WEBHOOK_SECRET>`)*
   - **Method:** `POST`
   - **Content Type:** *(leave empty or `application/json`)*
   - **Body:** *(leave empty)*
4. Save and enable the Applet.

---

## How It Works When Pressed

1. **Screen Context Check (~100ms):** The Cloudflare Worker queries `https://trmnl.com/api/display/current` and checks the active screen against `TRMNL_PLUGIN_ID`.
   - **Wrong screen:** Alexa immediately announces *"Oops! Looks like the plant dashboard isn't on your screen. Try it when it is ON"* and stops (GitHub Actions is never called).
   - **Matching screen:** Alexa immediately announces *"Working on watering your plants now, this might take a bit of time"* and dispatches GitHub Actions with `client_payload: { screen_verified: true }`.
2. **Background Sync:** GitHub Actions runs `sync.py` (skipping the duplicate screen check), marks all due/overdue plants as watered in Airtable using Eastern Time (`America/New_York`), commits any new plant assets, posts the updated payload to TRMNL, and plays a rotating VoiceMonkey completion message.

---

## Built-In Safeguards

- **Shared Secret & POST-Only:** Rejects `GET` (`405`) and unauthenticated `POST` (`401`) before touching TRMNL, VoiceMonkey, or GitHub Actions.
- **Duplicate Press Protection:** If pressed when 0 plants are due, no Airtable records are modified and Alexa announces that all plants are already hydrated.
- **No Double Screen-Check Race:** Because the worker passes `screen_verified: true`, a screen rotation during GitHub Actions startup won't abort a valid press.
- **Fail-Loudly Reporting:** Both the worker (returns HTTP `502` on GitHub dispatch failures) and `sync.py` (exits non-zero on Airtable/TRMNL errors) surface failures clearly.
