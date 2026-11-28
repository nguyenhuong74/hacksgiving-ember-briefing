#!/usr/bin/env bash
# sprite-setup.sh — run AFTER: Fly.io signup (no card) + `sprite login`.
# Sets up the Ember Briefing Sprite. Safe to re-run; it never deletes state.
# Docs: https://fly.io/docs/sprites/ , https://fly.io/docs/sprites/working-with-sprites
#
# CORRECTIONS from the real 2026-11-28 deploy (phase 1):
#  - `sprite login` alone is NOT enough: run `sprite org auth` next
#    (first attempt failed with a TLS handshake timeout — just retry it).
#  - `sprite file push` needs `-r` for directories; `-p` alone fails with
#    "is a directory". Pushing dir `agent/` to dest `/home/sprite/ember-briefing/`
#    copies the CONTENTS into that dir (no `agent/` subdir is created),
#    so move the files into `agent/` afterwards (see step 3b).
#  - Sprite URLs default to auth "sprite" (login wall). The digest is public
#    data, so set `--url-auth public` for the demo/judges (step 7b).
#  - Serve detached with nohup; `disown` is NOT available in the Sprite's sh.
set -euo pipefail

SPRITE="ember-briefing"
ORG="noctis-881"
DIR="$(cd "$(dirname "$0")" && pwd)"

echo "== 0. Org auth (second step after `sprite login`; retry on TLS timeout) =="
sprite org auth -o "$ORG" || sprite org auth -o "$ORG"
sprite org set-default "$ORG" || true

echo "== 1. Install the Sprites CLI (skip if already installed) =="
if ! command -v sprite >/dev/null 2>&1; then
  curl https://sprites.dev/install.sh | bash
  export PATH="$HOME/.local/bin:$PATH"
fi
sprite --version

echo "== 2. Create the Sprite (idempotent-ish: errors if it already exists) =="
sprite create -o "$ORG" "$SPRITE" || echo "(exists already, continuing)"
sprite use "$SPRITE"

echo "== 3. Push the agent code onto the Sprite =="
# -r = recursive (directories); -p = create parents. NOTE: pushing the
# directory `agent/` to /home/sprite/ember-briefing/ drops its CONTENTS
# there, NOT an `agent/` subdir — move them into place in 3b.
sprite file push -r -p "$DIR/agent" /home/sprite/ember-briefing/

echo "== 3b. Move files into the agent/ subdir =="
sprite exec -s "$SPRITE" --no-stdin -- mkdir -p /home/sprite/ember-briefing/agent
sprite exec -s "$SPRITE" --no-stdin -- mv /home/sprite/ember-briefing/brief.py /home/sprite/ember-briefing/gateway.py /home/sprite/ember-briefing/requirements.txt /home/sprite/ember-briefing/watchlist.json /home/sprite/ember-briefing/agent/

echo "== 4. Check what connectors the Sprite can reach =="
sprite exec -s "$SPRITE" --no-stdin -- python3 -c "
import sys; sys.path.insert(0, '/home/sprite/ember-briefing/agent')
import gateway, json
print(json.dumps(gateway.list_connectors(), indent=1)[:2000])
"

echo "== 5. First real run (dry-run: prints what it WOULD report) =="
sprite exec -s "$SPRITE" --no-stdin -- python3 /home/sprite/ember-briefing/agent/brief.py \
  --once --dry-run --state-dir /home/sprite/ember-briefing/state

echo "== 6. First real digest (saves to SQLite on the Sprite disk) =="
sprite exec -s "$SPRITE" --no-stdin -- python3 /home/sprite/ember-briefing/agent/brief.py \
  --once --state-dir /home/sprite/ember-briefing/state

echo "== 7. Serve the digest page (detached, survives exec disconnect) =="
sprite exec -s "$SPRITE" --no-stdin -- sh -c 'cd /home/sprite/ember-briefing/agent && nohup python3 brief.py --serve --state-dir /home/sprite/ember-briefing/state > /home/sprite/ember-briefing/serve.log 2>&1 < /dev/null & sleep 3; ps aux | grep -v grep | grep brief.py'

echo "== 7b. Make the Sprite URL public (digest is public data) =="
sprite config update --url-auth public
sprite info | grep -i -E "url|auth" || sprite info

echo "== 8. Checkpoint a good state =="
sprite checkpoint create --comment "first working digest"

echo "DONE. Sprite URL:"
sprite info | grep -i -E "url|name" || sprite info
