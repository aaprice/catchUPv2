# LEARNED

Q&A log of things asked while learning. Newest on top. Caveman style.
Entry format: `## YYYY-MM-DD — <question>` then answer (full explanation, code/ASCII ok).

## 2026-10-12 — How manually add shop items to Mirela's system prompt?

System prompt = one string built at `modules/01_raw_api/chat_memory.py:18-19`. Whatever in string = all Mirela know. Two ways get stock in.

**Option A — quick hack: edit persona text in JSON.**
`game/data/shop.json` -> append sentence to `persona`:
```json
"persona": "Wry, superstitious ember-merchant ... Never gives discounts above 20%. You sell: 3 Health Potions (heal 15 hp, 20 gold), 5 Red Tonics (heal 10 hp, 10 gold)..."
```
No code change. Downside: stock now live in two places. Change `stock` later -> persona stale -> she lie again.

**Option B — right way: build prompt from data.**
Replace `chat_memory.py` lines 18-19:
```python
root = Path(__file__).resolve().parents[2]
shop = json.loads((root / "game/data/shop.json").read_text())
items = {i["id"]: i for i in json.loads((root / "game/data/items.json").read_text())}

stock_lines = "\n".join(
    f"- {items[iid]['name']} x{qty}, {items[iid]['value']} gold: {items[iid]['description']}"
    for iid, qty in shop["stock"].items()
)
SYSTEM = (
    f"You are {shop['merchant']}. {shop['persona']}\n"
    f"Your stock (the ONLY things you sell):\n{stock_lines}\n"
    "Never invent items, prices, or effects not listed. Keep replies under 40 words."
)
```
- One source of truth: real `stock` from `shop.json` -> whatever there = what she sell.
- Names/effects from `items.json`: she say potion "heals 15 hp" (from data), no invented curse.
- "ONLY / never invent" line = tell her what do when thing not on list.

**Verify:**
```powershell
uv run python modules/01_raw_api/chat_memory.py
```
1. `/dump` -> stock list inside system message.
2. "got health potions?" -> yes, 20 gold, heals 15 hp.
3. "got a dragon egg?" -> no.
4. Set `health_potion` to `0` (or remove) in `shop.json`, restart -> answer change.

Gotcha: `items[iid]` -> `KeyError` crash if shop stock id not in `items.json`. `test_shop_stock_ids_exist` already guard -> run `uv run pytest` after editing `shop.json`.

## 2026-10-12 — Why Mirela (chat_memory.py) say health_potion "cursed, turn to ash"? Would temp near 0 make her less colorful?

**Part 1 — no code decide "cursed". Model make it up (hallucination).**

`modules/01_raw_api/chat_memory.py:18-19` build system prompt from `shop.json` but use only `merchant` + `persona`:
```python
SYSTEM = f"You are {shop['merchant']}. {shop['persona']} Keep replies under 40 words."
```
`stock` dict (where `health_potion: 3` live) **never sent**. Mirela no know inventory. Her "yes" = guess, not lookup. Ask for "dragon egg" -> likely also "yes".

Why curse/ash flavor:
```
no inventory in context -> model improvise
  persona cues: "superstitious" -> curses | "ember"/"Ashgrove" -> ash/burn | "crypt" -> dark tone | "wry" -> ominous joke
  temperature=0.8 (line 36) -> favour colorful pick
=> "Aye, little flame... but cursed. You'd turn to ash."
```
Analogy: improv actor with character sheet, no props list. Asked "got potions?" -> says yes + adds in-character twist.

Prove: `/dump` (no stock in messages) · ask for fake item · `/forget` + repeat same question (answers vary).

Fix = **grounding** (put real data in context):
```python
stock = ", ".join(f"{k} x{v}" for k, v in shop["stock"].items())
SYSTEM = (f"You are {shop['merchant']}. {shop['persona']} "
          f"Your ONLY stock: {stock}. Never invent items or effects not listed. "
          "Keep replies under 40 words.")
```
Later modules do it better: tool call (`get_stock()`) instead of pasting data.

**Part 2 — temperature = randomness knob, not truth knob.**

Model score every next token; temperature reshape odds before pick:
```
next-token odds after "They're..."
                 temp 0.0      temp 0.8      temp 1.5
"fine"           ████████████  ███████       ████
"cursed"         ██            ████          ████
"glowing"        ▏             ██            ███
"haunted"        ▏             █             ███
                 always top    usually top,  near-uniform,
                               sometimes not chaotic
```
- Low (~0): ~always top token -> blander, repetitive, ~deterministic (same Q -> same A).
- High: unlikely tokens picked more -> flavor, variety, weird tangents.

Catch: low temp no fix hallucination. Still no stock list -> just same top guess every time. If "cursed" = top guess, temp 0 lock it in forever. Persona words still pull to dark twist.
```
no data + temp 0.8 -> different made-up answer each run
no data + temp 0   -> SAME made-up answer each run
data    + temp 0.8 -> accurate, varied wording
data    + temp 0   -> accurate, predictable
```
Analogy: temperature = how much actor ad-libs. Grounding = handing them props list. Less ad-lib != has list.

Rule of thumb: facts/tool calls/JSON -> low (0–0.3). Character/flavor/brainstorm -> higher (0.7–1.0). Accuracy -> real data in context; temperature can't do that. Demo: `modules/01_raw_api/sampling.py`.

## 2026-10-12 — Is an "agent" a server on my PC that I make API uploads to for responses?

Backwards. Agent = **client** on your PC. **Model** = server.

**Three separate parts:**

| Part | What it is | Where it runs |
|---|---|---|
| Model (LLM) | Text goes in, text comes out. Keeps no memory between calls and can't touch anything. | Anthropic's cloud for Claude, or local Ollama/llama.cpp on `localhost` |
| Harness / agent loop | The program that builds the prompt, calls the model, runs tools and repeats | Your PC: the Claude Code process, OpenCode, or `lib/harness.py` |
| Tools / MCP servers | Read file, run bash, `validate_level_json` | Your PC. MCP servers are local subprocesses. |

"Agent" means all three together. The model on its own is just autocomplete.

```
 YOUR PC                                    SERVER (cloud or localhost)
┌───────────────────────────────┐          ┌───────────────────────┐
│ you ─► Harness loop           │  HTTPS   │ Model                 │
│          │   ▲                │ ───────► │ keeps no memory       │
│          ▼   │ result         │ ◄─────── │ replies: text OR      │
│        Tools / MCP (ember)    │          │ "call tool X(args)"   │
└───────────────────────────────┘          └───────────────────────┘
```

**The loop** (matches `Agent.run` at `lib/harness.py:79`):
```python
for turn in range(max_turns):
    reply = llm.chat(system, messages, tools)  # API call to model server
    if not reply.tool_calls: return reply.text
    for call in reply.tool_calls:
        messages.append(run_tool_locally(call))  # your PC, permission prompts happen here
```

**Fixes to your mental model:**
- You don't upload anything to an agent. You talk to the harness on your PC, and the harness makes the API calls.
- The model keeps nothing between calls, so the harness resends the whole history every time. That's why context windows and token counts matter.
- The model only asks for a tool call. The harness actually runs it. Think of the model as a brain in a jar and the harness as its hands.
- You can swap the model and keep the same agent by changing `LLM_PROFILE` in `.env`. With Ollama, everything runs on your PC.

**Analogy:** the model is a consultant on the phone who forgets every call, so you read them the case notes each time. The harness is you at the desk, doing what they suggest and calling back with the results.

**Exception:** cloud agents (claude.ai/code, scheduled routines, an Agent SDK app deployed as a service) do run the loop on a remote server, and there you really do send requests to it. It's the same split inside: the loop and tools live there, and they call the model API.
