# Demo script — Hacksgiving 2026 entry "Ember Briefing Sprite"

Goal of the demo: prove in ~60–90 seconds that a real agent lives on a
real Sprite, uses real connectors, and produces a real briefing from live
data. Video demos earn "bonus points" (hacksgiving page) but do not affect
the score — keep it short and honest, no staged data.

## Shot list (record the terminal + browser, 9:16 or 16:9, either is fine)

1. **(0–10 s) The Sprite exists.** Terminal: `sprite list` → `ember-briefing`
   running; `sprite info` → show the Sprite URL
   (`https://ember-briefing-<org>.sprites.app`). Say: "One Sprite, one
   agent, its own Linux computer."
2. **(10–30 s) A real run.** Terminal:
   `sprite exec -s ember-briefing -- python3 agent/brief.py --once`
   Show live output: new free bounties found on make.fun just now, with
   real slugs / pots / deadlines. Point at the screen: "No keys — the
   make.fun API is public, the agent only reads it."
3. **(30–50 s) The connector.** Browser: open the Fly.io dashboard →
   Connectors → OpenRouter (BYOK key, stored encrypted in the org),
   granted to `ember-*`. Then terminal: `GET /v1/gateway/list` output (or
   the Gateway Playground) showing the connector live. Say: "The brain
   goes through the gateway — zero API keys on the box."
4. **(50–70 s) The digest on the web.** Browser: open the Sprite URL →
   the Vietnamese morning briefing renders. Click `/digest.json` to show
   the same data as JSON. Say: "It wakes on request — the Sprite sleeps
   when idle, so it costs almost nothing."
5. **(70–90 s) The memory.** Terminal: run `--once` a second time → output
   says "no new free bounties" (SQLite remembered). Say: "It
   never tells me the same thing twice."

## What NOT to show

- No wallet addresses, no API keys, no seed phrases on screen. The
  make.fun API key is never used by this agent — do not paste it anywhere.
- No fake data: if the live run finds zero new bounties, show that
  honestly ("no new free bounties today") — the results section and the
  memory demo still prove the loop works.
- No claims about prices or winnings. The digest reports facts only.

## X post draft (post from @noctisbitcoin, tag @flydotio)

> My Hacksgiving agent lives on a @flydotio Sprite: it watches free
> make.fun coding bounties + my results, remembers what it already told
> me, and writes my morning briefing in Vietnamese — brain via the
> OpenRouter connector, zero keys on the box. 🇻🇳
> Demo: [video link] Code: [repo link] #Hacksgiving

Vietnamese version for the caption (optional, same post):

> Agent Hacksgiving của mình sống trên Sprite của @flydotio: canh bounty
> code miễn phí trên make.fun + kết quả bài đã nộp, nhớ những gì đã báo,
> viết bản tin sáng bằng tiếng Việt — não dùng connector OpenRouter,
> không có key nào nằm trên máy.

## Submission (Google Form, before Mon Nov 30 15:00 Saigon)

- Code link: public GitHub repo URL (see README open question #1).
- Demo link: the X post URL (or the video file link).
- Description (1–2 sentences, paste as-is):
  "Ember Briefing Sprite is a personal morning-briefing agent living on
  one Fly.io Sprite. It polls the public make.fun API for new free coding
  bounties and results, remembers what it already reported with SQLite
  memory on the Sprite's disk, and serves a short Vietnamese digest on
  the Sprite's URL — its LLM brain runs through the OpenRouter connector
  and no API keys ever sit on the box."
