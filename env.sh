# Ember Briefing Sprite — gateway env (OpenRouter BYOK connector).
# Source before launching brief.py:  . /home/sprite/ember-briefing/env.sh
# Connection Ef59oNY7hdGSgKwYO18D3g, Live, policy prefix "ember-".
# NOTE 2026-11-28: the code default model
# meta-llama/llama-3.3-70b-instruct:free is NOT in the gateway catalog
# anymore (10 :free models listed 21:2x); ernie-5.5-flash-preview:free
# was verified live via the gateway, so it is set explicitly here.
export EMBER_OPENROUTER_CONN="https://api.sprites.dev/v1/gateway/openrouter/Ef59oNY7hdGSgKwYO18D3g"
export EMBER_OPENROUTER_MODEL="baidu/ernie-5.5-flash-preview:free"
