"""Sprites-gateway client.

How connectors work (https://fly.io/docs/sprites/concepts/connectors/):
  - A connector stores the credential in the Fly.io org, NOT on the Sprite.
  - The Sprite calls the gateway:
        https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/<path>
  - NO Authorization header: the gateway identifies the calling Sprite from
    Fly.io's request signature. Calls made from anywhere else get 401.
  - Discover what is attached with GET https://api.sprites.dev/v1/gateway/list
    (from inside the Sprite). The list response gives each provider's
    gateway_base_url and a usage_snippet; not-yet-set-up providers come with
    a setup_url instead.
  - Access is deny-by-default: a connector with no policy refuses every
    Sprite (403 "connection denies all sprites by default"). Grant access
    in the dashboard via name prefix / labels / allow-all.

This module is deliberately small and honest:
  - list_connectors()  -> what the Sprite can actually reach right now.
  - openrouter_chat()  -> LLM call through the managed OpenRouter connector.
  - pinecone_upsert() / pinecone_query() -> vector memory through Pinecone.
All three degrade gracefully (return None / raise a clear error) when the
connector is not attached, so `brief.py` can fall back to local-only mode.
"""

import json
import os
import subprocess

GATEWAY_BASE = "https://api.sprites.dev/v1/gateway"
LIST_URL = GATEWAY_BASE + "/list"


def _run_curl(url, payload=None, timeout=60):
    """HTTP via curl: urllib hit IncompleteRead on large chunked
    responses in this environment; curl downloads them cleanly, and
    curl ships preinstalled on Sprites."""
    cmd = ["curl", "-sS", "--fail", "--max-time", str(timeout), url]
    if payload is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", json.dumps(payload)]
    proc = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
    if proc.returncode != 0:
        raise RuntimeError("curl exit %d: %s"
                           % (proc.returncode,
                              proc.stderr.decode("utf-8", "replace")[:300]))
    return json.loads(proc.stdout.decode("utf-8"))


def _get(url, timeout=30):
    return _run_curl(url, timeout=timeout)


def _post(url, payload, timeout=60):
    return _run_curl(url, payload=payload, timeout=timeout)


def list_connectors():
    """Return the gateway list response (providers, base URLs, setup URLs).

    Must be called from inside a running Sprite; from a laptop it 401s.
    """
    return _get(LIST_URL)


def find_connector(list_resp, provider):
    """Find a connected provider in the list response.

    The list response shape (per the connectors doc) carries, per provider,
    a gateway_base_url when connected, or a setup_url when not. We look for
    the provider key case-insensitively and return its gateway_base_url.
    Returns None when the provider is not connected.
    """
    if not isinstance(list_resp, dict):
        return None
    providers = list_resp.get("providers") or list_resp.get("connections") or {}
    if isinstance(providers, dict):
        items = providers.values()
    else:
        items = providers
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("provider") or item.get("name") or "").lower()
        if provider.lower() in name:
            return item.get("gateway_base_url") or item.get("gateway_url")
    return None


# ---------------------------------------------------------------- OpenRouter
# Managed connector: enable with one click in the dashboard, no OpenRouter
# account or key of our own. Usage bills to the Sprites plan, so ONLY call
# free models (model ids ending in ":free").
# Gateway path (SnoreCenter live example): POST /v1/chat/completions

def openrouter_chat(base_url, model, messages, timeout=120):
    """Chat completion through the OpenRouter managed connector.

    base_url: gateway_base_url for openrouter, e.g.
      https://api.sprites.dev/v1/gateway/openrouter/<connection_id>
    model:    a free model id, e.g. "meta-llama/llama-3.3-70b-instruct:free".
              Confirm the exact id from the OpenRouter catalog at build time
              (GET <base_url>/v1/models through the gateway); free-model ids
              change, so never hard-code blindly.
    messages: OpenAI-style [{"role": "user", "content": "..."}].
    Returns the assistant text, or raises on gateway/provider error.
    """
    if ":free" not in model:
        raise ValueError("refusing non-free model %r (cost control)" % model)
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 800,
    }
    resp = _post(base_url.rstrip("/") + "/v1/chat/completions", body, timeout=timeout)
    return resp["choices"][0]["message"]["content"]


# ------------------------------------------------------------------ Pinecone
# First-party connector (changelog Nov 20, 2026): reads, writes and queries
# vectors in an index BY NAME, and generates embeddings / reranks with
# Pinecone's hosted models.
# Known gaps (community.fly.io, Nov 2026):
#   - the connector cannot CREATE indexes -> create the index in the
#     Pinecone dashboard first, then point the connector at it.
#   - index dimension must match the embedding model you use.
# Live examples (SnoreCenter): POST /rerank (bge-reranker-v2-m3),
#   POST /indexes/<name>/query, upsert to /indexes/<name>/vectors.
# The exact upsert path differs by Pinecone API version; the two shapes
# below are the ones the connector documents. If the connector answers
# 404/403 on one shape, try the other and record which worked in the
# build log — do not silently pretend it worked.

def pinecone_upsert(base_url, index, vectors, namespace="ember-briefing"):
    """Store vectors: vectors = [{"id": str, "values": [float...],
    "metadata": {...}}]. Returns the gateway response."""
    url = base_url.rstrip("/") + "/indexes/%s/vectors/upsert" % index
    return _post(url, {"vectors": vectors, "namespace": namespace})


def pinecone_query(base_url, index, vector, top_k=5,
                   namespace="ember-briefing"):
    """Nearest neighbours for a query vector. Returns matches with scores
    and metadata (id, score, metadata)."""
    url = base_url.rstrip("/") + "/indexes/%s/query" % index
    return _post(url, {
        "vector": vector,
        "topK": top_k,
        "namespace": namespace,
        "includeMetadata": True,
    })


def pinecone_embed(base_url, texts, model="multilingual-e5-large"):
    """Embed texts with a Pinecone hosted model (connector-side inference).
    Returns a list of vectors, one per text. Model + dimension must match
    the index created in the Pinecone dashboard."""
    url = base_url.rstrip("/") + "/embed"
    resp = _post(url, {"model": model, "inputs": texts})
    # Pinecone inference response shape: {"data": [{"values": [...]}, ...]}
    # or {"embeddings": [{"values": [...]}]} depending on API version.
    data = resp.get("data") or resp.get("embeddings") or []
    return [d.get("values") or d.get("embedding") for d in data]


def env(name, default=None):
    return os.environ.get(name, default)
