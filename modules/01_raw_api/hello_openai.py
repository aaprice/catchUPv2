"""M01 ex3 — same request, OpenAI format
    (/v1/chat/completions).

    uv run python modules/01_raw_api/hello_openai.py
    uv run python modules/01_raw_api/hello_openai.py "Name three crypt monsters"
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lib.llm import load_env  # noqa: E402
from lib.profiles import resolve  # noqa: E402  [v2]  (only reads .env; no SDK)

load_env()
HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
_cfg = resolve(None)
MODEL = _cfg.get("model") or "qwen3:8b"   # [v2] profile-aware
if _cfg.get("provider") != "ollama":
    sys.exit(f"hello_openai.py uses Ollama's OpenAI-compatible endpoint; profile {_cfg['profile']} is {_cfg['provider']}. "
             "Try modules/01_raw_api/chat_memory.py (uses lib adapters).")
prompt = sys.argv[1] if len(sys.argv) > 1 else "In one sentence: what is a roguelike?"

request_body = {
    "model": MODEL,
    "temperature": 0.7,
    "messages": [                                    # ENTIRE conversation every time (stateless!)
        {"role": "system", "content": "You are terse game-design expert. Max 2 sentences."},
        {"role": "user", "content": prompt},
    ],
    "stream": False,                                 # True = tokens arrive as NDJSON chunks
    "max_tokens": 200,                               # qwen3 reasoning counts here; Ollama's `think` is ignored on /v1
}


print("=== REQUEST  POST", f"{HOST}/v1/chat/completions")
print(json.dumps(request_body, indent=2))

req = urllib.request.Request(f"{HOST}/v1/chat/completions", data=json.dumps(request_body).encode(),
                             headers={"Content-Type": "application/json"})

t0 = time.perf_counter()
with urllib.request.urlopen(req, timeout=300) as r:
    resp = json.loads(r.read())

elapsed = time.perf_counter() - t0
u = resp["usage"]
tps = u["completion_tokens"] / elapsed

print("\n=== RESPONSE ===")
print(json.dumps(resp, indent=2))
assistant_message = resp["choices"][0]["message"]["content"]
print(assistant_message)
finish_reason = resp["choices"][0]["finish_reason"]
print(f"\nStop reason: {finish_reason}")
print(f"\nPrompt Tokens: {u['prompt_tokens']}")
print(f"\nCompletion Tokens: {u['completion_tokens']}")
print(f"\nTotal Tokens: {u['total_tokens']}")
print(f"\n{elapsed:.2f}s, ~{tps:.0f} tok/s")

print("\nThat's the whole API. Every SDK/agent/harness = layers on top of this POST.")
