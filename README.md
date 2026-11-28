# Hacksgiving 2026 — "Ember Briefing Sprite"

A personal morning-briefing agent that lives on a Fly.io Sprite.
It watches noctis's make.fun coding bounties and free-mint world — using
**only public, keyless data** — and writes a short Vietnamese digest.

## The entry (what the judges get)

- **What it is:** a small Python agent (`agent/brief.py`) running on one
  Sprite. It polls the public make.fun API (no key needed), remembers what
  it already reported in SQLite on the Sprite's persistent disk, and serves
  the latest digest as a web page on the Sprite's own HTTPS URL.
- **Connector used (through the Sprites gateway, zero keys on the box):**
  **OpenRouter (BYOK — bring your own key)** — the agent's brain. Every LLM call
  goes through `https://api.sprites.dev/v1/gateway/openrouter/Ef59oNY7hdGSgKwYO18D3g/v1/chat/completions`.
  The key lives encrypted in the Fly.io org (added 2026-11-28 ~21:25, connection
  `Ef59oNY7hdGSgKwYO18D3g`, status Live, access policy name prefix `ember-`).
  We only call **free** models (`:free`), so LLM cost is $0. Managed OpenRouter
  does NOT exist for org noctis-881 (verified in the dashboard 2026-11-28) —
  BYOK is the only OpenRouter path. Pinecone was deliberately skipped:
  SQLite dedupe on the Sprite's disk is enough (see `connectors.md`).
- **What it never touches:** no wallet, no seed phrase, no make.fun API key,
  no private keys. Public endpoints only.

## Rules / deadline (verified 2026-11-28)

Source: https://fly.io/hacksgiving and the @flydotio X post
2126336578658128019.

- Hackathon Nov 23–29, 2026. **Submissions close midnight PST Sunday Nov 29
  = Mon Nov 30, 08:00 UTC = Mon Nov 30, 15:00 Saigon.**
- Build a personal agent that **runs on a Sprite** and **uses at least one
  Sprites connector**. Project must be built during Hacksgiving week.
- **Share:** post the agent on X / Bluesky / LinkedIn / Reddit with a short
  demo, tag @flydotio. (Video demos earn "bonus points".)
- **Submit:** send code link + demo + 1–2 sentences via the Google Form
  linked on the hacksgiving page, before the deadline.
- **Prizes:** $2,500 grand prize, $1,000 weirdest, 3 prizes total. Winners
  announced Tue Dec 1 by email. 1 entry per developer. You need a Fly.io
  account to enter.

## Cost control (important — no card on file)

Source: https://fly.io/docs/about/free-trial/ (updated 2026-11-22).

- Every new account starts on the **Free plan, $1 credit, NO credit card
  needed** (one-time credit, expires after 7 days). Free plan covers Sprites
  (up to 3), Machines (up to 3), 5 GB volumes.
- **Do NOT add a card.** With a card you get $5/month, but if usage crosses
  $5 the org moves to Pay As You Go automatically and the whole month is
  billed from the first cent. Stay on the $1 no-card credit.
- Sprite metered prices (https://fly.io/docs/sprites/ / sprites.dev):
  CPU $0.07/CPU-hour, RAM $0.04375/GB-hour, hot storage $0.000683/GB-hour.
  Sprites are **free when idle** (warm/cold states are not billed) — they
  sleep ~30 s after the last request/activity and wake on the next request.
- Budget for the build: keep the Sprite's *active* time low. Roughly, 4–6
  active hours of a 1-CPU / 2 GB Sprite ≈ $0.70–$0.95 — just inside the $1
  credit. Work in bursts (`sprite exec`), checkpoint often, let it sleep
  between bursts. Check usage on the dashboard Billing page.
- OpenRouter BYOK calls bill to the user's own OpenRouter account — only
  ever call `:free` models, so LLM cost is $0.

## Build plan (time budget ≈ 1 day, now → Nov 30 15:00 Saigon)

| # | Step | Time | Owner |
|---|------|------|-------|
| 1 | ~~Sign up Fly.io (email, **no card**), verify $1 credit on Free plan~~ — **DONE 2026-11-28 ~20:47**: account vieclammebimsua@gmail.com, name noctis, org Personal "noctis-881", Free $0/mo ("No card needed", $1 starter credit). No card, no phone. | 20 min | parent (browser) |
| 2 | Install Sprites CLI, `sprite login`, `sprite create ember-briefing` | 15 min | parent |
| 3 | ~~Dashboard → Connectors: OpenRouter connector~~ — **DONE 2026-11-28 ~21:25**: OpenRouter **BYOK** connector created (user's own key, connection `Ef59oNY7hdGSgKwYO18D3g`, Live, name prefix `ember-`, only sprite `ember-briefing` authorized); verified from inside the Sprite (440 models, 10 `:free`; test call on `baidu/ernie-5.5-flash-preview:free` OK); Pinecone skipped — SQLite dedupe suffices | 30–45 min | parent (browser) + user (key) |
| 4 | `sprite file push` the `agent/` code, `sprite exec -- python3 agent/brief.py --once` — verify a real digest renders (live make.fun data) | 1–2 h | parent |
| 5 | `sprite exec -- python3 agent/brief.py --serve` → check the Sprite URL serves the digest; `sprite checkpoint create` | 30 min | parent |
| 6 | Record the demo (see `demo-script.md`), post on X as @noctisbitcoin tagging @flydotio | 1 h | parent + user (X post) |
| 7 | Public code link (GitHub repo — see open question below) + Google Form submit before Nov 30 15:00 Saigon | 30 min | parent |

## How the agent works

```
make.fun public API (no key)                Sprite disk (SQLite)
  GET /api/competitions  ──> new free bounties ──> seen_bounties table
  GET /api/competitions/<slug>/leaderboard ──> results for watchlist
        │                                            │
        ▼                                            ▼
  OpenRouter (BYOK connector) ──> drafts the Vietnamese digest
  SQLite (on-disk) ──> dedupe / recall of past briefings
        │
        ▼
  digest served at https://<sprite>-<org>.sprites.app/  (+ /digest.json)
```

- **New-bounty scan:** `GET /api/competitions` (verified keyless
  2026-11-28). Free = `entryFeesUsd == "0.00"` and `deadline` in the future.
  New = `publishedAt` after last run / slug not in `seen_bounties`.
- **Results check:** for each slug in `agent/watchlist.json`, fetch the
  public leaderboard and look for handle `calm-lark-40`; report rank /
  `prize_rank` changes only.
- **Digest language:** Vietnamese, short, numbers only (pot, deadline in
  Saigon time, rank). No price predictions, no advice to enter anything
  that costs money — free bounties only, same rule as always.
- **Scheduling:** the agent does NOT run 24/7. It runs `--once` on demand
  (triggered by `sprite exec` or an HTTP hit to `/run`), and `--serve`
  keeps the digest page up. A long loop is possible via the Sprite tasks
  API (`PUT /v1/tasks` on `/.sprite/api.sock`, max 1 h, renewable) — see
  `agent/brief.py --loop` (holds a task, sleeps between runs).

## Files

- `agent/brief.py` — the agent: polling, SQLite state, digest, HTTP server.
- `agent/gateway.py` — Sprites-gateway client (list connectors, OpenRouter
  chat, Pinecone upsert/query). No `Authorization` header by design.
- `agent/watchlist.json` — make.fun slugs to watch for results + handle.
- `agent/requirements.txt` — empty: stdlib only, nothing to install.
- `sprite-setup.sh` — commands to run once logged in (create sprite, push
  files, first run, checkpoint).
- `connectors.md` — exact connector setup + gateway calls + known gaps.
- `demo-script.md` — demo video shot list + X post draft.

## Open questions (need the user / parent)

1. **Public code link:** the submission needs a link to the code. GitHub
   username confirmed: **Nguyenhuong74**. Create a new public repo
   `hacksgiving-ember-briefing` under that account and push this code
   (GitHub is NOT linked to his make.fun account; this is a separate,
   new repo). GitHub sign-in is via Google — no GitHub password.
2. ~~Pinecone free account~~ — **skipped**: SQLite dedupe on the Sprite's
   disk is enough; no Pinecone connector is used.
3. **X demo post:** post from @noctisbitcoin tagging @flydotio — X login in
   the browser is currently rate-limited; the user may need to post it
   himself, or the parent retries the browser.
4. **Sprite name / org:** `ember-briefing` is the planned name; the Sprite
   URL will be `https://ember-briefing-<org-id>.sprites.app` (org id shown
   by `sprite info`).

## Sources (all read 2026-11-28)

- https://fly.io/hacksgiving
- https://fly.io/docs/sprites/ (Sprites overview, updated 2026-11-12)
- https://fly.io/docs/sprites/concepts/connectors/ (updated 2026-11-23)
- https://fly.io/docs/sprites/working-with-sprites (CLI, lifecycle, URLs)
- https://fly.io/docs/about/free-trial/ (Free plan: $1, no card; updated 2026-11-22)
- https://fly.io/changelog/another-batch-of-sprites-connectors/ (Apify,
  Browserbase, Pinecone, Temporal Cloud first-party; AssemblyAI, Linear,
  Sentry US, Stripe, Tavily community — Nov 20, 2026)
- https://community.fly.io/t/hearth-a-personal-agent-on-one-sprite-wired-up-entirely-through-sprites-connectors-hacksgiving/29175
  (Hearth: personal agent, 7 connectors, free tiers)
- https://community.fly.io/t/uncle-vern-a-scambaiter-that-sleeps-on-a-sprite-until-a-scammer-writes-back-hacksgiving/29193
  (Uncle Vern: tasks API to stay awake, Pinecone memory, SQLite on disk)
- https://community.fly.io/t/sprites-connector-gaps-agentmail-webhooks-ids-with-attachments-apify-run-sync-ollama-v1-systemone/29187
  (known connector gaps)
- https://github.com/itsolaph/snorecenter (live example: gateway discovery
  via `GET /v1/gateway/list`, zero keys on the box)
- make.fun API verified keyless 2026-11-28: `GET /api/competitions`,
  `GET /api/competitions/<slug>`, `GET /api/competitions/<slug>/leaderboard`
