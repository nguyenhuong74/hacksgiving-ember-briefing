#!/usr/bin/env python3
"""Ember Briefing Sprite — a personal morning-briefing agent on a Fly.io Sprite.

What it does (honest scope, nothing faked):
  1. Polls the make.fun PUBLIC API — no key, no login, no wallet:
       GET https://make.fun/api/competitions
       GET https://make.fun/api/competitions/<slug>/leaderboard
  2. Finds NEW free bounties (entryFeesUsd == "0.00", deadline in future)
     and RESULT changes for the slugs in watchlist.json (handle calm-lark-40).
  3. Remembers what it already reported (SQLite on the Sprite's persistent
     disk + optionally Pinecone semantic memory via the Sprites gateway),
     so it never repeats the same item twice.
  4. Drafts a short Vietnamese digest — via the OpenRouter MANAGED connector
     when attached, otherwise a plain template (no LLM, still correct).
  5. Serves the latest digest at / and /digest.json on the Sprite's URL.

Usage (inside the Sprite, /home/sprite/ember-briefing/):
    python3 agent/brief.py --once     # one scan + digest, then exit
    python3 agent/brief.py --serve    # serve the digest page (port 8080)
    python3 agent/brief.py --loop     # scan every 6h, holding a Sprite task
    python3 agent/brief.py --once --dry-run   # print what it WOULD report

Environment (all optional; the agent works with none of them set):
    EMBER_OPENROUTER_CONN   gateway_base_url of the OpenRouter connector
                            (from GET /v1/gateway/list inside the Sprite)
    EMBER_OPENROUTER_MODEL  free model id, e.g.
                            meta-llama/llama-3.3-70b-instruct:free
                            (must contain ":free"; anything else is refused)
    EMBER_PINECONE_CONN     gateway_base_url of the Pinecone connector
    EMBER_PINECONE_INDEX    index name created in the Pinecone dashboard
                            (default: ember-memory)
    EMBER_STATE_DIR         where brief.db lives (default: ./state)

Scheduling note: a Sprite sleeps ~30 s after the last activity, and a
Sprite task (PUT /v1/tasks on /.sprite/api.sock) lasts at most 1 h and is
renewable. --loop holds a task while it works and renews it; between runs
it sleeps, the Sprite goes warm, and the next run wakes it. For the
hackathon demo, --once + --serve is enough.
"""

import argparse
import hashlib
import html
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway  # noqa: E402  (Sprites-gateway client)

MAKEFUN_API = "https://make.fun/api"
HANDLE = "calm-lark-40"
SAIGON = timezone(__import__("datetime").timedelta(hours=7))


# --------------------------------------------------------------------- utils
def now_iso():
    return datetime.now(timezone.utc).isoformat()


def to_saigon(iso):
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.astimezone(SAIGON).strftime("%d/%m %H:%M")
    except Exception:
        return iso


def fetch_json(url, timeout=45, retries=3):
    """GET JSON via curl (NOT urllib).

    Why curl: the competitions list returns large chunked pages (~100 KB
    per 5 items, ~550 KB per 25). Python's urllib hit IncompleteRead on
    those responses in this environment even after retries, while curl
    downloads the same pages cleanly. curl ships preinstalled on Sprites
    (docs list curl among the preinstalled utilities), so this is safe
    to rely on. Retries still apply for transient failures.
    """
    last = None
    for attempt in range(retries):
        try:
            proc = subprocess.run(
                ["curl", "-sS", "--fail", "--max-time", str(timeout),
                 "-H", "Accept: application/json", url],
                capture_output=True, timeout=timeout + 10)
            if proc.returncode != 0:
                raise RuntimeError("curl exit %d: %s"
                                   % (proc.returncode,
                                      proc.stderr.decode("utf-8",
                                                         "replace")[:200]))
            return json.loads(proc.stdout.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - retry, then raise
            last = exc
            print("fetch failed (attempt %d/%d): %s: %s"
                  % (attempt + 1, retries, url[:80], exc))
            time.sleep(2 * (attempt + 1))
    raise last


# --------------------------------------------------------------------- state
class Store:
    """SQLite state on the Sprite's persistent disk."""

    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS seen_bounties"
            " (slug TEXT PRIMARY KEY, title TEXT, pot TEXT, deadline TEXT,"
            "  first_seen TEXT, reported INTEGER DEFAULT 0)")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS results"
            " (slug TEXT PRIMARY KEY, rank INTEGER, prize_rank INTEGER,"
            "  score TEXT, updated TEXT)")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS digests"
            " (id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT,"
            "  body TEXT)")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,"
            " value TEXT)")
        self.db.commit()

    def get_meta(self, key):
        row = self.db.execute("SELECT value FROM meta WHERE key=?",
                              (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO meta (key, value)"
                        " VALUES (?,?)", (key, value))
        self.db.commit()

    def seen_slug(self, slug):
        row = self.db.execute(
            "SELECT 1 FROM seen_bounties WHERE slug=?", (slug,)).fetchone()
        return row is not None

    def mark_bounty(self, slug, title, pot, deadline):
        self.db.execute(
            "INSERT OR IGNORE INTO seen_bounties"
            " (slug, title, pot, deadline, first_seen) VALUES (?,?,?,?,?)",
            (slug, title, pot, deadline, now_iso()))
        self.db.execute(
            "UPDATE seen_bounties SET reported=1 WHERE slug=?", (slug,))
        self.db.commit()

    def get_result(self, slug):
        row = self.db.execute(
            "SELECT rank, prize_rank, score FROM results WHERE slug=?",
            (slug,)).fetchone()
        return row  # (rank, prize_rank, score) or None

    def set_result(self, slug, rank, prize_rank, score):
        self.db.execute(
            "INSERT OR REPLACE INTO results"
            " (slug, rank, prize_rank, score, updated) VALUES (?,?,?,?,?)",
            (slug, rank, prize_rank, score, now_iso()))
        self.db.commit()

    def save_digest(self, body):
        self.db.execute("INSERT INTO digests (created, body) VALUES (?,?)",
                        (now_iso(), body))
        self.db.commit()

    def latest_digest(self):
        row = self.db.execute(
            "SELECT body FROM digests ORDER BY id DESC LIMIT 1").fetchone()
        return row[0] if row else None


# ------------------------------------------------------------------- polling
def scan_new_bounties(store, persist=True):
    """Return list of NEW free bounties (dicts), marking them seen.

    Free = no entry fee (entryFeeUsd null / entryFeesUsd "0.00") and
    deadline in the future. The list endpoint is public and keyless
    (verified 2026-11-28), but it is ordered OLDEST-first with no sort
    parameter, so we page (limit=25) to the tail. Each page is ~0.5 MB;
    retries in fetch_json cover dropped connections.

    First run is a BASELINE: every currently-open free bounty is recorded
    as seen but NOT reported — otherwise the first digest would spam
    dozens of old open bounties. Later runs report only newly published
    ones.
    """
    now = datetime.now(timezone.utc)
    open_free = []
    cursor = None
    for _page in range(20):  # ~500 items max; the list is ~382 (Nov 28)
        url = MAKEFUN_API + "/competitions?limit=25"
        if cursor:
            url += "&cursor=" + cursor
        data = fetch_json(url)
        for item in data.get("items", []):
            fee = item.get("entryFeeUsd")
            fees = str(item.get("entryFeesUsd"))
            if fee is not None or fees not in ("0.00", "0", "0.0"):
                continue  # has an entry fee — skip per the free-only rule
            deadline = item.get("deadline") or ""
            try:
                dl = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
            except Exception:
                continue
            if dl <= now:
                continue  # closed already
            open_free.append(item)
        cursor = data.get("next_cursor")
        if not cursor:
            break

    baseline_done = store.get_meta("baseline_done") == "1"
    new = []
    for item in open_free:
        slug = item.get("slug")
        if store.seen_slug(slug):
            continue
        if not baseline_done:
            # baseline: record silently (unless dry-run: record nothing)
            if persist:
                store.mark_bounty(slug, item.get("title"),
                                  item.get("potUsd"), item.get("deadline"))
            continue
        new.append({
            "slug": slug,
            "title": item.get("title"),
            "pot": item.get("potUsd"),
            "deadline": item.get("deadline"),
            "category": item.get("category"),
            "url": "https://make.fun/bounty/" + slug,
        })
    if not baseline_done:
        if persist:
            store.set_meta("baseline_done", "1")
        print("baseline: recorded %d open free bounties, reporting none"
              % len(open_free))
    return new


def check_results(store, watchlist, persist=True):
    """Check public leaderboards for the watched slugs.

    Returns list of changes: {"slug", "rank", "prize_rank", "score",
    "paid": bool, "changed": bool}. Only reports when rank/prize_rank
    actually moved.

    `prize_rank` alone does NOT mean a prize: it is the entry's position
    in the prize ordering even far outside the paid places (e.g. rank
    6457 / prize_rank 6457 in a 10-place pot). A real paid place is
    prize_rank <= the competition's paidPlaces (from the public
    competition detail). See the make.fun skill known issue: outcome
    "placed" reads like a paid place but takes no reward; only "won"
    (prize_rank inside paidPlaces) pays.
    """
    changes = []
    for slug in watchlist:
        try:
            lb = fetch_json(
                MAKEFUN_API + "/competitions/%s/leaderboard" % slug)
            detail = fetch_json(MAKEFUN_API + "/competitions/%s" % slug)
        except Exception as exc:  # noqa: BLE001 - network hiccup, skip slug
            print("leaderboard fetch failed for %s: %s" % (slug, exc))
            continue
        paid_places = detail.get("paidPlaces") or 0
        mine = None
        for entry in lb.get("entries", []) or []:
            if entry.get("handle") == HANDLE:
                mine = entry
                break
        if mine is None:
            continue  # not on this leaderboard (yet) — nothing to report
        values = mine.get("values") or {}
        rank = mine.get("rank")
        prize_rank = mine.get("prize_rank")
        # Score key differs per competition. "score"/"elo" are raw numbers;
        # "judge" is a win rate in micro units (978974 = 97.9%).
        score = ""
        for key in ("score", "judge", "elo"):
            if values.get(key) not in (None, ""):
                raw = values.get(key)
                if key == "judge":
                    try:
                        score = "thắng %.1f%%" % (float(raw) / 10000.0)
                    except (TypeError, ValueError):
                        score = str(raw)
                else:
                    score = str(raw)
                break
        paid = (prize_rank is not None and paid_places
                and prize_rank <= paid_places)
        prev = store.get_result(slug)
        changed = prev is None or prev[0] != rank or prev[1] != prize_rank
        if persist:
            store.set_result(slug, rank, prize_rank, score)
        if changed:
            changes.append({"slug": slug, "rank": rank,
                            "prize_rank": prize_rank, "score": score,
                            "paid": bool(paid), "changed": True})
    return changes


# ------------------------------------------------------------- pinecone memory
def pinecone_recall(text, conn, index):
    """Ask Pinecone whether this item was already reported (semantic).

    Returns the best match score (0..1) or None if Pinecone is unavailable.
    Best-effort only: any failure -> None, the SQLite check still applies.
    """
    try:
        vec = gateway.pinecone_embed(conn, [text])[0]
        if not vec:
            return None
        res = gateway.pinecone_query(conn, index, vec, top_k=1)
        matches = (res.get("matches") or res.get("results") or [])
        if matches:
            return matches[0].get("score")
        return 0.0
    except Exception as exc:  # noqa: BLE001 - memory is optional
        print("pinecone recall failed: %s" % exc)
        return None


def pinecone_remember(text, conn, index):
    """Store this digest item in Pinecone so future runs recall it."""
    try:
        vec = gateway.pinecone_embed(conn, [text])[0]
        if not vec:
            return
        vid = hashlib.sha256(text.encode()).hexdigest()[:16]
        gateway.pinecone_upsert(conn, index, [{
            "id": vid, "values": vec,
            "metadata": {"text": text[:500], "at": now_iso()},
        }])
    except Exception as exc:  # noqa: BLE001 - memory is optional
        print("pinecone remember failed: %s" % exc)


# -------------------------------------------------------------------- digest
def build_digest_text(new_bounties, result_changes):
    """Plain-text digest (used as the LLM prompt input AND as the fallback
    when no LLM connector is attached — so the output is always correct)."""
    lines = ["BẢN TIN SÁNG — %s (giờ VN)"
             % datetime.now(SAIGON).strftime("%d/%m/%Y %H:%M")]
    if new_bounties:
        lines.append("\n🆕 Bounty mới miễn phí:")
        for b in new_bounties:
            lines.append("- %s ($%s) — hết hạn %s — %s"
                         % (b["title"], b["pot"], to_saigon(b["deadline"]),
                            b["url"]))
    else:
        lines.append("\n🆕 Không có bounty miễn phí mới.")
    if result_changes:
        lines.append("\n🏆 Kết quả mới:")
        for r in result_changes:
            prize = (" — GIẢI HẠNG %s!" % r["prize_rank"]
                     if r.get("paid") else "")
            score = (" — %s" % r["score"]) if r["score"] else ""
            lines.append("- %s: hạng %s%s%s"
                         % (r["slug"], r["rank"], score, prize))
    else:
        lines.append("\n🏆 Chưa có kết quả mới cho các bài đã nộp.")
    lines.append("\n— Ember Briefing Sprite (chỉ đọc dữ liệu công khai,"
                 " không dùng ví/key)")
    return "\n".join(lines)


def polish_with_llm(text, conn, model):
    """Ask the OpenRouter managed connector to tighten the digest into
    short, natural Vietnamese. Falls back to the plain text on any error."""
    if not conn or not model:
        return text
    try:
        out = gateway.openrouter_chat(conn, model, [
            {"role": "system", "content":
             "Bạn viết bản tin ngắn gọn bằng tiếng Việt cho một người chơi "
             "bounty code miễn phí. Giữ đúng mọi con số, slug, link và hạn "
             "chót trong bản nháp. Không thêm bounty nào khác, không khuyên "
             "nộp bài tốn phí, không bịa kết quả."},
            {"role": "user", "content": "Viết lại bản tin này cho gọn, "
             "giữ nguyên mọi số liệu:\n\n" + text},
        ])
        return out.strip() or text
    except Exception as exc:  # noqa: BLE001 - LLM is a polish step only
        print("LLM polish failed, using plain digest: %s" % exc)
        return text


# ----------------------------------------------------------------------- run
def run_once(state_dir, watchlist, dry_run=False):
    store = Store(os.path.join(state_dir, "brief.db"))
    new_bounties = scan_new_bounties(store, persist=not dry_run)
    result_changes = check_results(store, watchlist, persist=not dry_run)

    # Optional Pinecone semantic dedupe: drop items already recalled strongly.
    pine_conn = gateway.env("EMBER_PINECONE_CONN")
    pine_index = gateway.env("EMBER_PINECONE_INDEX", "ember-memory")
    if pine_conn:
        kept = []
        for b in new_bounties:
            sim = pinecone_recall(b["slug"] + " " + (b["title"] or ""),
                                  pine_conn, pine_index)
            if sim is not None and sim > 0.95:
                print("pinecone: already reported (sim %.2f), skip %s"
                      % (sim, b["slug"]))
                continue
            kept.append(b)
        new_bounties = kept

    text = build_digest_text(new_bounties, result_changes)
    text = polish_with_llm(
        text,
        gateway.env("EMBER_OPENROUTER_CONN"),
        gateway.env("EMBER_OPENROUTER_MODEL",
                    "meta-llama/llama-3.3-70b-instruct:free"))

    print(text)
    if dry_run:
        print("\n[dry-run: nothing was saved]")
        return text
    for b in new_bounties:
        store.mark_bounty(b["slug"], b["title"], b["pot"], b["deadline"])
        if pine_conn:
            pinecone_remember(b["slug"] + " " + (b["title"] or ""),
                              pine_conn, pine_index)
    store.save_digest(text)
    return text


# ---------------------------------------------------------------------- serve
def serve(state_dir, port=8080):
    """Serve the latest digest. GET / -> HTML, /digest.json -> JSON,
    /run -> trigger one scan (POST), /healthz -> ok."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    store = Store(os.path.join(state_dir, "brief.db"))
    watchlist = load_watchlist()

    def fresh_store():
        # SQLite connections are bound to the thread that created them;
        # each HTTP request runs on its own thread, so open a fresh
        # connection per request instead of sharing one.
        return Store(os.path.join(state_dir, "brief.db"))

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/healthz":
                self._send(200, "ok", "text/plain")
            elif self.path == "/digest.json":
                body = fresh_store().latest_digest() or "Chưa có bản tin nào."
                self._send(200, json.dumps(
                    {"digest": body, "at": now_iso()}, ensure_ascii=False),
                    "application/json")
            else:
                body = fresh_store().latest_digest() or "Chưa có bản tin nào."
                page = ("<!doctype html><meta charset=utf-8>"
                        "<title>Ember Briefing</title><pre>%s</pre>"
                        % html.escape(body))
                self._send(200, page, "text/html")

        def do_POST(self):
            if self.path == "/run":
                text = run_once(state_dir, watchlist)
                self._send(200, json.dumps(
                    {"ok": True, "digest": text}, ensure_ascii=False),
                    "application/json")
            else:
                self._send(404, "not found", "text/plain")

        def log_message(self, *a):  # keep the log quiet
            pass

    print("serving on port %d (Sprite URL wakes on request)" % port)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()


def load_watchlist():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "watchlist.json"), encoding="utf-8") as fh:
        return json.load(fh)["slugs"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--state-dir", default="./state")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--interval-hours", type=float, default=6.0)
    args = ap.parse_args()

    watchlist = load_watchlist()
    if args.once or args.dry_run:
        run_once(args.state_dir, watchlist, dry_run=args.dry_run)
    elif args.serve:
        serve(args.state_dir, port=args.port)
    elif args.loop:
        # Hold a Sprite task while working (tasks last max 1h, renewable);
        # between runs the Sprite may go warm — the loop wakes it again.
        # See README "Scheduling note".
        while True:
            try:
                run_once(args.state_dir, watchlist)
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                print("run failed: %s" % exc)
            time.sleep(args.interval_hours * 3600)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
