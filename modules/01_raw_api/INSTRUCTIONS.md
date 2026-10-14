# M01 — Exercise walkthrough

Companion to [README.md](README.md). For each exercise: **what** to do, **why** it matters, **steps**, **done when**.
Try it yourself first. Solution sketches hidden in `<details>` blocks; open them only when stuck.

---

## 0. Big idea first: what's a "token" and why count it?

```
"Mirela sells potions"  ──tokenizer──►  [Mir][ela][ sells][ pot][ions]   = 5 tokens
```

- Token = chunk of text (~¾ of an English word). Model reads and writes tokens, not characters.
- **Prompt tokens** (`in`) = everything you *send*: system prompt + full history + new message.
- **Output tokens** (`out`) = what the model *writes back*.
- Cost, latency, and context-window limit are all measured in tokens.
  - Cloud API: you pay per token.
  - Local (Ollama): you "pay" in time and VRAM. More prompt tokens = slower first token.

Server is **stateless** — remembers nothing. So every turn you resend whole conversation:

```
turn 1 send: [system, u1]                       ~ S + 1 msg
turn 2 send: [system, u1, a1, u2]               ~ S + 3 msgs
turn 3 send: [system, u1, a1, u2, a2, u3]       ~ S + 5 msgs
...
turn N send: [system, ...everything..., uN]     ~ S + (2N-1) msgs
```

Each call bigger than last. Total billed across N turns = 1 + 2 + 3 + ... + N ≈ **N²/2**.
Analogy: SQL query with no cursor — every page request re-selects all prior rows. That's why harnesses *compact* history (M04).

Where token counts come from — server tells you, in the response:

| Engine | prompt tokens field | output tokens field |
|---|---|---|
| Ollama native `/api/chat` | `prompt_eval_count` | `eval_count` |
| OpenAI-compatible | `usage.prompt_tokens` | `usage.completion_tokens` |
| Anthropic `/v1/messages` | `usage.input_tokens` | `usage.output_tokens` |

`lib/llm.py` normalizes all three into `reply.usage = {"in": n, "out": n}`. You already see it printed by `chat_memory.py` after every reply (`[123 prompt tok | ...]`).

---

## Exercise 1 ★ — Streaming in `hello.py`  ✅ (you've done this)

**What:** set `"stream": True`, read response line by line, print tokens as they arrive.

**Why:** proves streaming = same tokens, different delivery. Server sends many small JSON lines (NDJSON) instead of one big JSON. Model not smarter or faster overall — user just sees words sooner (better UX, lower *perceived* latency). Last chunk (`"done": true`) carries the stats (`prompt_eval_count`, `eval_count`).

```
stream:false  ─────────── wait ───────────► { whole answer + stats }
stream:true   ─► {"A"} ─► {" rogue"} ─► {"like"} ─► ... ─► {done:true, stats}
```

**Done when:** `uv run python modules/01_raw_api/hello.py` prints text word-by-word under `=== STREAM`, then token stats at the end.

Your current diff already does this.

---

## Exercise 2 ★ — `/tokens` command in `chat_memory.py`  ✅ (you've done this)

**What:** add a `/tokens` command that shows **cumulative** tokens across *all* calls so far in this session.

**Why:** the per-turn number (`123 prompt tok`) only shows *this* call. You want to *feel* the total bill growing faster than the conversation. 10 short turns might total thousands of prompt tokens because each turn resends everything. This is the single most important cost intuition for agents: agents run dozens of turns, each resending tools + history.

**Steps:**

1. Open `modules/01_raw_api/chat_memory.py`. Find the `while True:` loop with the `/forget` and `/dump` branches.
2. Decide where totals live. Two options:
   - **(a) DIY:** make your own counters before the loop (`total_in = 0`, `total_out = 0`, `calls = 0`) and add `reply.usage["in"]` / `reply.usage["out"]` after each `llm.chat(...)`.
   - **(b) Use what lib already tracks:** `lib/llm.py` keeps `llm.total_usage = {"in", "out", "calls"}` and updates it on every `chat()` call (see `lib/llm.py:141`). Read it.
   Do (a) once to understand it, then notice (b) exists — that's how real SDKs/harnesses do it.
3. Add a new branch next to `/forget`: `if user == "/tokens": print(...); continue`.
   Print: number of calls, total prompt tokens, total output tokens, grand total.
4. Bonus: also print *last call's* prompt tokens next to the total, so you see per-turn vs cumulative side by side.
5. Update the docstring at top of file to list `/tokens` (keep docs honest).

**Experiment (the real point):**

1. Run `uv run python modules/01_raw_api/chat_memory.py`.
2. Chat ~6–10 turns. After each turn, type `/tokens`. Write down total prompt tokens.
3. Notice: per-turn prompt tokens grow roughly linearly; the **total** grows like a curve (≈N²/2).
4. Type `/forget`, chat one turn, `/tokens` again → per-turn number drops back near the system-prompt size, but total keeps all past spend (money already spent stays spent).

```
turn:        1    2    3    4    5
per-call in: 200  260  330  400  470     ← linear-ish (history growing)
cumulative:  200  460  790  1190 1660    ← quadratic-ish (sum of above)
```
(numbers illustrative; yours depend on model + replies)

**Done when:** `/tokens` prints sensible totals, and you can explain why cumulative grows faster than per-turn.

<details><summary>Solution sketch</summary>

```python
    if user == "/tokens":
        t = llm.total_usage
        print(f"{t['calls']} calls | {t['in']} prompt tok | {t['out']} output tok | "
              f"{t['in'] + t['out']} total")
        continue
```
DIY version: `total_in += reply.usage.get("in", 0)` right after the `llm.chat(...)` line, same for `out`.
</details>

---

## Exercise 3 ★★ — `hello_openai.py` (same request, OpenAI dialect)  ✅ (you've done this)

**What:** new file `modules/01_raw_api/hello_openai.py`. Send the same chat request to Ollama's OpenAI-compatible endpoint `http://localhost:11434/v1/chat/completions`. Print the raw response. Compare with `hello.py`'s output.

**Why:** most of the world (vLLM, LM Studio, llama.cpp, Gemini, OpenRouter...) speaks the **OpenAI dialect**. Learn it once, talk to anything. Comparing shapes side by side shows what an adapter (`lib/llm.py`) has to paper over — like JDBC drivers hiding vendor SQL quirks.

**Steps:**

1. Copy `hello.py` → `hello_openai.py`.
2. Change URL: `f"{HOST}/v1/chat/completions"`.
3. Change body to OpenAI shape:
   - keep `model`, `messages`, `stream: False` (start non-streaming; simpler)
   - `temperature` goes **top-level**, not inside `options`
   - drop `options` / `num_ctx` / `think` (Ollama-only knobs)
   - optional: `max_tokens: 200`
4. Print the full response JSON (`json.dumps(resp, indent=2)`).
5. Pull out text and tokens: `resp["choices"][0]["message"]["content"]`, `resp["usage"]`.

**What to look for (diff vs native):**

| | Ollama native | OpenAI-compatible |
|---|---|---|
| answer text | `message.content` | `choices[0].message.content` (a **list** of choices) |
| tokens | `prompt_eval_count` / `eval_count` | `usage.prompt_tokens` / `usage.completion_tokens` |
| stop reason | `done_reason` | `choices[0].finish_reason` |
| timing | `total_duration`, `eval_duration` (ns) | none — you time it yourself |

**Done when:** script prints an answer + token usage, and you can name 3 shape differences.

<details><summary>Solution sketch (body + parse)</summary>

```python
request_body = {
    "model": MODEL,
    "messages": [...same as hello.py...],
    "temperature": 0.7,
    "stream": False,
}
req = urllib.request.Request(f"{HOST}/v1/chat/completions", data=json.dumps(request_body).encode(),
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=300) as r:
    resp = json.loads(r.read())
print(json.dumps(resp, indent=2))
print(resp["choices"][0]["message"]["content"], resp["usage"])
```
Note: qwen3 may emit `<think>` text here since `think: False` isn't an OpenAI field. Add `/no_think` to the user prompt if it does.
</details>

---

## Exercise 4 ★★ — Few-shot Mirela

**What:** add 2 example exchanges to Mirela's prompt. Chat 10 turns before and after; compare how consistent her voice is.

**Why:** "Show, don't tell." Adjectives in a persona ("gruff, witty") are vague; the model guesses. One concrete example of the exact tone/length beats a paragraph of description. You'll use this everywhere: JSON formats, judge rubrics, tool-call style.

**Steps:**

1. Run current `chat_memory.py`, ask 10 varied things (prices, haggling, "do you sell swords?", small talk). Note: does she stay in character? stay under 40 words? invent items?
2. Add few-shot examples. Two ways — try both:
   - **(a) In the system prompt** as text:
     ```
     Example:
     Customer: How much for the potion?
     Mirela: <a reply in exactly the voice you want>
     ```
   - **(b) As fake prior messages** at the start of the list sent to `llm.chat`:
     `[system, {"role":"user",...}, {"role":"assistant",...}, {"role":"user",...}, {"role":"assistant",...}, *history]`
     Model treats them as things "it already said" → strong style anchor.
3. Make examples use only **real stock** (from `shop.json`) so you don't teach her to hallucinate.
4. Repeat the same 10 questions. Compare.
5. Run `/tokens` both times: few-shot costs extra prompt tokens on **every** call. Trade-off: consistency vs cost.

**Done when:** you can say whether voice got more consistent, and what it cost in tokens per call.

---

## Exercise 5 ★★★ — Anthropic Messages format to Ollama

**What:** send the same request to `http://localhost:11434/v1/messages` in **Anthropic** format.

**Why:** this is the exact wire format Claude Code uses. Ollama speaking it = you can point Claude Code at a local model (M06). Understanding the shape demystifies "the harness" — it's just this POST in a loop.

**Steps:**

1. Copy `hello_openai.py` → `hello_anthropic.py`.
2. URL: `f"{HOST}/v1/messages"`.
3. Body differences:
   - `system` is a **top-level string**, not a message. Remove the system message from `messages`.
   - `max_tokens` is **required** (e.g. 200). Request fails without it.
   - `messages` contains only `user` / `assistant` roles.
4. Headers: add `"anthropic-version": "2023-06-01"` (real Claude API requires it; Ollama tolerates it). Real API also needs `x-api-key` — Ollama doesn't.
5. Parse: answer is `resp["content"][0]["text"]` (content = **list of blocks**: `text`, `tool_use`, ...). Tokens in `resp["usage"]["input_tokens"/"output_tokens"]`. Stop reason `resp["stop_reason"]`.

**Done when:** you get an answer back and can fill in the third column of the README's dialect table from your own output.

<details><summary>Solution sketch (body + parse)</summary>

```python
request_body = {
    "model": MODEL,
    "system": "You are terse game-design expert. Max 2 sentences.",
    "messages": [{"role": "user", "content": prompt}],
    "max_tokens": 200,
}
headers = {"Content-Type": "application/json", "anthropic-version": "2023-06-01"}
...
print(resp["content"][0]["text"], resp["usage"], resp["stop_reason"])
```
</details>

---

## Checklist

- [x] 1. Streaming in `hello.py`
- [x] 2. `/tokens` in `chat_memory.py` + 10-turn experiment
- [x] 3. `hello_openai.py` + list 3 shape differences
- [ ] 4. Few-shot Mirela, before/after comparison + token cost
- [ ] 5. `hello_anthropic.py`

Takeaways to be able to say out loud before moving to M02:
1. LLM API = one stateless HTTP POST. "Memory" = you resending history.
2. Tokens in grow every turn; total cost ≈ N²/2. Always track usage.
3. Three dialects, same idea; differences (list vs object, string vs object args, where `system` lives) are where bugs hide.
4. Examples > adjectives. But every prompt token is paid on every call.
