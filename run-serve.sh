#!/bin/sh
# Launch the Ember Briefing digest server (detached).
# Run via: sprite exec -s ember-briefing --no-stdin -- sh /home/sprite/ember-briefing/run-serve.sh
# Env (OpenRouter gateway conn + :free model) comes from env.sh next to it.
. /home/sprite/ember-briefing/env.sh
cd /home/sprite/ember-briefing/agent
nohup python3 brief.py --serve --state-dir /home/sprite/ember-briefing/state > /home/sprite/ember-briefing/serve.log 2>&1 < /dev/null &
echo "launched server pid $!"
