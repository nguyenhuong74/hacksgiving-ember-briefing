#!/usr/bin/env python3
"""One-off verification of the OpenRouter BYOK gateway connector.

Run ONLY from inside the Sprite (gateway 401s elsewhere).
Prints: models list (:free ids), one :free chat call, non-free refusal.
"""
import sys
import json

sys.path.insert(0, "/home/sprite/ember-briefing/agent")
import gateway  # noqa: E402

BASE = "https://api.sprites.dev/v1/gateway/openrouter/Ef59oNY7hdGSgKwYO18D3g"
DEFAULT_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

# 1. Models list through the gateway
free = []
try:
    models = gateway._get(BASE + "/v1/models")
    ids = [m.get("id") for m in models.get("data", [])]
    free = [i for i in ids if i and ":free" in i]
    print("models total: %d, free: %d" % (len(ids), len(free)))
    print("free models: " + json.dumps(free[:20]))
except Exception as exc:  # noqa: BLE001
    print("MODELS LIST FAILED: %s" % exc)

# 2. Pick model: default if available, else first :free
model = DEFAULT_MODEL if DEFAULT_MODEL in free else (free[0] if free else DEFAULT_MODEL)
print("test model: %s" % model)

# 3. One :free chat call
try:
    out = gateway.openrouter_chat(
        BASE, model,
        [{"role": "user", "content": "Trả lời đúng một từ: OK."}],
        timeout=120)
    print("CHAT OK model=%s" % model)
    print("reply: %r" % out[:300])
except Exception as exc:  # noqa: BLE001
    print("CHAT FAILED model=%s: %s" % (model, exc))

# 4. Non-free model must be refused (code-level guard, no HTTP call)
try:
    gateway.openrouter_chat(
        BASE, "meta-llama/llama-3.3-70b-instruct",
        [{"role": "user", "content": "hi"}])
    print("REFUSAL FAILED: non-free model was accepted!")
except ValueError as exc:
    print("REFUSAL OK: %s" % exc)
except Exception as exc:  # noqa: BLE001
    print("REFUSAL other error: %s: %s" % (type(exc).__name__, exc))
