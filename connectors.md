# Sprites connectors — exact setup + exact calls

Source: https://fly.io/docs/sprites/concepts/connectors/ (updated 2026-11-23),
https://fly.io/changelog/another-batch-of-sprites-connectors/ (Nov 20, 2026).

## The model in one paragraph

A connector = a credential stored encrypted in the Fly.io **org** + an
access policy (deny-by-default) + a gateway URL. The Sprite calls

    https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/<path>

with **no `Authorization` header** — the gateway identifies the Sprite from
Fly.io's request signature, checks the policy, and forwards the call with
the stored credential attached. **The Sprite never holds the provider
token.** A call from anywhere that is not a running Sprite gets 401.
A connector with no access policy refuses every Sprite (403).

Setup is in the dashboard: org → **Connectors** → **Add connection**.
Grant access per connector via **Name Prefix** (e.g. `ember-`), **Sprite
Labels**, or **Allow all** (flagged as broad — avoid). The connector detail
page shows the exact gateway URL; the **Gateway Playground** at the bottom
fires a real request from a chosen Sprite without writing code — use it to
verify each connector before the demo.

Discovery from inside the Sprite (no code needed, works for any agent):

    GET https://api.sprites.dev/v1/gateway/list

The response lists connected providers with `gateway_base_url` and a
`usage_snippet`, and not-yet-set-up providers with a `setup_url`.
Every Sprite also ships the **`sprite-api-gateway` skill** pre-installed
for Claude Code / Cursor / Codex / Gemini, so a coding agent inside the
Sprite discovers connectors in plain language.

## Connector 1 — OpenRouter (BYOK): the agent's brain

- **Type:** BYOK connector (bring your own key). Managed OpenRouter does
  NOT exist for org noctis-881 (verified in the dashboard 2026-11-28) —
  the user's own OpenRouter key was added in the dashboard 2026-11-28
  ~21:25. Connection `Ef59oNY7hdGSgKwYO18D3g`, status **Live**, access
  policy name prefix `ember-` (only sprite `ember-briefing` authorized).
  Usage bills to the user's own OpenRouter account — only `:free` models
  are ever called, so LLM cost is $0.
- **Why it counts as "using a connector":** every LLM call the agent makes
  goes through the gateway. No model call ever happens with a key on the box.
- **Call (exact):**

      POST https://api.sprites.dev/v1/gateway/openrouter/Ef59oNY7hdGSgKwYO18D3g/v1/chat/completions
      Content-Type: application/json
      {"model": "<free-model-id>", "messages": [...], "temperature": 0.3}

  (No `Authorization` header. The gateway attaches the stored key.)
- **Verified 2026-11-28 ~21:29 from inside the Sprite:** connection visible
  via `gateway.list_connectors()`; models list through the gateway = 440
  models, 10 with `:free`; test call on `baidu/ernie-5.5-flash-preview:free`
  returned `CHAT OK`, reply `'OK'`. NOTE: the code's old default
  `meta-llama/llama-3.3-70b-instruct:free` is no longer in the gateway's
  `:free` catalog — the live model is set in `EMBER_OPENROUTER_MODEL`
  (currently `baidu/ernie-5.5-flash-preview:free`).
- **Cost control:** only call models whose id ends in `:free`. `brief.py`
  refuses any other model. Confirm the exact free-model id at build time
  with `GET <gateway_base>/v1/models` through the gateway — free-model ids
  change, so the code takes it from `EMBER_OPENROUTER_MODEL` (default is a
  documented example, not a promise).
- **Code:** `agent/gateway.py::openrouter_chat`, called from
  `agent/brief.py::polish_with_llm`. If the connector is absent, the agent
  still produces a correct plain-text digest (LLM is polish only).

## Connector 2 — Pinecone: NOT used

Deliberately skipped 2026-11-28. The agent's memory is SQLite dedupe on
the Sprite's disk, which is enough for a digest that only needs
slug-level dedupe. No Pinecone account, index, or connector was created.
(For reference: the connector cannot create indexes — see Known gaps.)

## Connectors we deliberately did NOT use (and why)

- **Apify** (first-party): runs Actors / reads datasets — powerful, but our
  data already has a public JSON API, so a scraper adds nothing. Known gap:
  `run-sync-get-dataset-items` is blocked (403); the 3-step
  start → poll → read works instead.
- **Box** (files): would archive digests to Box, but the Sprite's own disk
  already persists them, and Box upload/version endpoints are currently
  limited (open wishlist item). Keep as a stretch goal, not core.
- **GitHub** (OAuth): would let the agent read/write a repo, but the agent
  does not need repo access — the public submission repo is created by hand
  under the user's GitHub account Nguyenhuong74.
- **Tavily / Browserbase / AssemblyAI / Linear / Stripe / Sentry /
  Temporal Cloud**: real connectors, irrelevant to a read-only digest.

## Known connector gaps (checked Nov 28, 2026 — community.fly.io)

- Apify: `run-sync-*` endpoints refused; use start/poll/read.
- Ollama: `/v1/systemone` (decision model `clef`) blocked; new free
  Ollama accounts return 402 "Add usage credits" on cloud models.
- AgentMail: `/v0/webhooks` blocked; message ids containing `=` refused.
- Box: upload goes to `upload/files/content` through the gateway, not
  `2.0/files/content`; upload/version endpoints limited.
- Pinecone: cannot create indexes via the connector.
- `sprite file push` to an existing folder can report "does not exist" —
  use `-p` (see `sprite-setup.sh`).
