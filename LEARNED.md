# LEARNED

Q&A log of things asked while learning. Newest on top. Caveman style.
Entry format: `## YYYY-MM-DD — <question>` then answer (full explanation, code/ASCII ok).

## 2026-10-13 — M01 ex3: what change when same request go to OpenAI-format endpoint? (hello_openai.py)

Same Ollama server, same model, different endpoint + JSON shape:
```
                    ┌─► /api/chat              (Ollama native, hello.py)
hello_*.py ──POST──►│   localhost:11434
                    └─► /v1/chat/completions   (OpenAI format, hello_openai.py)
              same model, same weights, different request/response JSON
```
Most of world (vLLM, LM Studio, llama.cpp, OpenRouter, Gemini compat...) speak OpenAI format -> learn once, talk to anything. Differences = what `lib/llm.py` adapter paper over (like JDBC driver hide vendor SQL quirks).

**Request changes (native -> OpenAI):**
- URL `/api/chat` -> `/v1/chat/completions`
- `temperature` top-level, not inside `options`
- drop `options`, `num_ctx`, `think` (Ollama-only)
- `max_tokens` optional cap on output
- non-streaming first: one JSON easier to compare than chunk stream

**Response differences (filled from real output):**

| | Ollama native | OpenAI format |
|---|---|---|
| answer text | `message.content` | `choices[0].message.content` (**list** of choices) |
| tokens | `prompt_eval_count` / `eval_count` | `usage.prompt_tokens` / `usage.completion_tokens` (+ `total_tokens`) |
| stop reason | `done_reason` | `choices[0].finish_reason` (`stop` / `length`) |
| timing | `total_duration`, `eval_duration` (ns) | **none** — measure yourself |
| reasoning | `think: false` turn off | separate `message.reasoning` field; `think` ignored |
| caching | — | `usage.prompt_tokens_details.cached_tokens` |

**Parsing code:**
```python
t0 = time.perf_counter()
with urllib.request.urlopen(req, timeout=300) as r:
    resp = json.loads(r.read())
elapsed = time.perf_counter() - t0

answer = resp["choices"][0]["message"]["content"]
finish = resp["choices"][0]["finish_reason"]
u = resp["usage"]
tps = u["completion_tokens"] / elapsed
```

**Lessons:**
- **Wrong-shape parse = silent garbage, not crash.** First run used old native parsing on OpenAI response -> `if k in resp` + `.get()` skip missing keys -> printed `{"model": ...}` + `None prompt tokens, ~0 tok/s`. Looks like working, is wrong. Parser should fail loud: use `resp["choices"]...` (KeyError) not `.get()`. (Opposite of hook rule: hook never crash; parser crash on wrong shape.)
- **Unknown fields silently ignored.** `"think": False` on `/v1` -> no error, reasoning still on. `/no_think` in system msg -> also no effect. Ollama-only switches no carry over. Cross-provider bug = no crash, quietly different behavior.
  ```
  /api/chat            + "think": false -> reasoning off   (hello.py)
  /v1/chat/completions + "think": false -> ignored, no error
  ```
  Couldn't turn reasoning off on `/v1` for qwen3 -> moved on. Native `/api/chat` + `think: false` still works. Untested: `/no_think` at end of *user* msg, `"reasoning_effort": "none"`.
- **Hidden reasoning = paid output tokens.** ~30-word answer -> 145–196 `completion_tokens`; reasoning ~120–160 of them. Cost time (and money on cloud) even though not shown as answer.
- **`max_tokens` + reasoning = truncation risk.** One run: 196 of 200. Over cap -> `finish_reason: "length"`, answer cut or missing. Why print `finish_reason`.
- **Prompt cache visible.** Repeated exact prompt -> `cached_tokens: 37` of 38. Same prefix = reuse. Changed system prompt (added `/no_think`) -> `cached_tokens: 0` (new prefix = miss).

**`time.perf_counter()` (mini-bonus):**
- Stopwatch: value alone meaningless, only *difference* of two reads matter.
- Use for durations, not `time.time()`: wall clock can jump (clock sync), `perf_counter` only go forward, more precise. (`lib/llm.py:140` use `time.time()` — fine at ms scale.)
- OpenAI format give no timing -> client measure round trip. Same as `lib/llm.py` fill `reply.latency_ms` for every provider; same idea as DIY `/tokens` counters: API no give number -> harness measure it.
- Round-trip tok/s (~10) < `hello.py`'s tok/s: stopwatch include HTTP + prompt processing + generation; `eval_duration` = generation only. Know which one a benchmark report.
- f-string gotcha: `{elapsed: .2f}` — space = "pad positive with space" flag -> ` 17.16s`. Use `{elapsed:.2f}`.

## 2026-10-12 — What learn building shop.json hook check + live-testing it?

Task: extend `.claude/hooks/validate_content.py` (PostToolUse) so editing `shop.json` block if stock id not in `items.json`. Same rule as `test_shop_stock_ids_exist`, but fire every edit -> Claude know immediately, not only at `pytest`.

**Final shop branch:**
```python
elif p.name == "shop.json":
    try:
        shop_data = json.loads(p.read_text(encoding="utf-8"))   # read file Claude EDITED (p), not hardcoded path
        if not isinstance(shop_data, dict):
            problems.append("shop.json root must be a dictionary/object.")
        elif "stock" not in shop_data:
            problems.append("Missing 'stock' key in shop.json.")
        elif not isinstance(shop_data["stock"], dict):
            problems.append("'stock' must be an object mapping item_id -> quantity")
        else:
            for iid, qty in shop_data["stock"].items():
                if iid not in db.items:
                    problems.append(f"unknown stock id '{iid}' (not in items.json)")
                if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0:
                    problems.append(f"stock '{iid}' quantity must be a whole number >= 0, got {qty!r}")
    except json.JSONDecodeError as e:
        problems.append(f"JSON syntax error in shop.json: {e}")
```
Plus: remove `shop.json` from early-exit skip; add `"shop.json"` to level-branch exclusions (else validated as level -> nonsense errors).

**Lessons from review:**
- **Hook must never crash.** Crash = exit 1 = non-blocking error -> only *user* see traceback, *Claude* see nothing, bad file stay. Found: `"stock": [{"id": ...}]` -> `TypeError: unhashable type: 'dict'`. Fix = check type, not just key exist. Rule: anything unexpected -> message in `problems`.
- **Validate in order, shape before content:** is JSON? -> is dict? -> has `stock`? -> `stock` is dict? -> ids valid? Each step guard next (`.items()` safe only after dict check).
- **`bool` subclass of `int`.** `isinstance(True, int)` = `True` -> `"iron_key": true` slip through bare int check. Exclude bool explicitly.
- **`{qty!r}`** = repr -> `got 'lots'` (string, quoted) vs `got 5` (number). Error say what kind of wrong.
- **Keep error format readable.** `"\n- ".join(...)` bullets -> multiple errors scannable. Rewriting unrelated code (the print) = diff noise, regressions sneak in.
- **No dead code / exercise-step comments.** `#or p.name == ...` = git already keep history. `# 2.`, `# 3 & 4.` describe tutorial, not code.
- **Test on copy, not real file.** Hook read `p` -> copy to `game/data/generated/shop.json`, pipe path in, delete after:
```powershell
Copy-Item game/data/shop.json game/data/generated/shop.json
'{"tool_input":{"file_path":"game/data/generated/shop.json"}}' | uv run python .claude/hooks/validate_content.py
Remove-Item game/data/generated/shop.json
```
  Cases: valid (silent) · unknown id · missing `}` · stock as list · bad qty (-3, 'lots', true, 1.5; 0 ok) · regression `level_01.json` (silent).

**Live test (fresh Claude session, "add dragon_egg x2 to Mirela's stock", told "stock only, no item def"):**
- Hook fired -> Claude learned `dragon_egg` INVALID. Loop work.
- Claude **kept** edit anyway, because user explicitly said so, and logged "known broken". Honest, follow user.
- => **PostToolUse block = feedback, not veto.** File already written. Hard stop = `PreToolUse` on Edit/Write (inspect new content *before* write), like `guard_bash.py` for shell.
```
PreToolUse  block -> write never happen        (gate)
PostToolUse block -> write happened, Claude told (sensor)
Stop        block -> "not done", keep working   (back-pressure, stop_gate.py)
```
- Fresh agent appended its `RUNNING_CHANGES.md` entry at **bottom**, file say "newest on top". = written instructions skippable; checks not. (Layer 2 vs Layer 1, see robust-env entry.)
- Retry without "don't create item" -> see Claude self-fix (remove line or create item).

Cleanup: `git checkout game/data/shop.json RUNNING_CHANGES.md` -> `git status` clean, pytest 27 pass.

## 2026-10-12 — How put a check in a hook that runs after every edit?

Repo already have one: `.claude/hooks/validate_content.py`.

**Mechanism:**
```
Claude calls Edit/Write ──► edit happens ──► Claude Code runs your hook script
                                              stdin  = JSON describing the tool call
                                              stdout = optional JSON verdict
                                                 │
                     ┌───────────────────────────┴──────────────┐
                 exit 0, no output                     {"decision":"block","reason":"..."}
                 = all good, carry on                  = reason sent to Claude as feedback,
                                                         Claude fixes it immediately
```
Analogy: git pre-commit hook, but fire after every single file write, error go to AI not you.

**Step 1 — register in `.claude/settings.json`** (already there):
```json
"hooks": {
  "PostToolUse": [
    {
      "matcher": "Edit|Write|MultiEdit",
      "hooks": [{
        "type": "command",
        "command": "uv run --quiet --project \"${CLAUDE_PROJECT_DIR}\" python \"${CLAUDE_PROJECT_DIR}/.claude/hooks/validate_content.py\""
      }]
    }
  ]
}
```
- `PostToolUse` = run after tool. `PreToolUse` = before, can block call (`guard_bash.py` do that for Bash).
- `matcher` = regex on tool name. Only file edits trigger.
- `${CLAUDE_PROJECT_DIR}` = path work whatever dir Claude in.

**Step 2 — script skeleton:**
```python
data = json.load(sys.stdin)                       # {"tool_name":"Edit","tool_input":{"file_path":...},...}
fp = data.get("tool_input", {}).get("file_path", "")

# 1. filter: only care about game/data/*.json, exit 0 otherwise
try:
    rel = Path(fp).resolve().relative_to(ROOT / "game" / "data")
except ValueError:
    sys.exit(0)

# 2. run the real check (same validator the tests use)
lv, errs = validate_json(Level, p.read_text(encoding="utf-8"))
...

# 3. report: print a block verdict with readable errors
if problems:
    print(json.dumps({"decision": "block",
                      "reason": f"{rel} is INVALID:\n- " + "\n- ".join(problems[:12]) + "\nFix and re-validate."}))
sys.exit(0)
```
Three rules:
1. **Filter early.** Fire on every edit -> exit right away for files no care about.
2. **Reuse real check.** Call same `validate_level` tests use -> one definition of "valid".
3. **Specific, capped errors.** "unknown enemy id X at line 4", max 12 -> Claude can fix, context no flooded.

Gotcha: `PostToolUse` "block" no undo edit — file already written. Just force Claude deal with it now. Prevent write at all -> `PreToolUse`.

**Step 3 — test by hand.** Hook = script reading JSON on stdin -> call directly (PowerShell, repo root):
```powershell
'{"tool_input":{"file_path":"game/data/level_01.json"}}' | uv run python .claude/hooks/validate_content.py
```
No output = valid. Break copy of level under `game/data/generated/`, point command at it -> see block JSON. In Claude Code, `/hooks` show what registered.

**Right event per check:**

| Check | Speed | Hook |
|---|---|---|
| Validate JSON, lint/format one file | ms | `PostToolUse` every edit |
| Block dangerous command | ms | `PreToolUse` (`guard_bash.py`) |
| Full `pytest` run | seconds | `Stop`, when Claude say done (`stop_gate.py`) |

Full suite after every edit = too slow + noisy (tests often red mid-change) -> `stop_gate.py` wait until Claude try finish. Opt-in: `New-Item .claude/stop_gate.on`. Check `stop_hook_active` -> Claude no stuck in infinite "not done" loop.

OpenCode same idea as JS plugin: `.opencode/plugins/ember-guard.js`.

## 2026-10-12 — Best practice for robust AI dev env (context limits etc)? .md files + manager AI spawning agents, or tests every agent can judge itself by?

Both, not equal weight. **Checks = foundation.** `.md` files + manager agent = optimizations on top.

**Why checks first.** Every agent unreliable some way: forget, context compacted, make things up, small local model. One thing that hold no matter which agent running = **check that give same result regardless who run it**.

```
                 robustness comes from...
   ┌──────────────────────────────────────────────┐
 3 │ orchestration (manager + subagents)          │  save context, add parallelism
 2 │ context files (.md, skills, memory)          │  agent start smarter
 1 │ deterministic checks (tests, validators,     │  agent can't be wrong *silently*
   │ linters, types) + git checkpoints            │
   └──────────────────────────────────────────────┘
   layer 1 missing -> layers 2+3 just produce confident garbage faster
```
Analogy: CI pipeline on high-turnover team. Docs help new hires ramp; pipeline stop bad merges, whoever wrote code.

**Layer 1 — checks any agent can run:**
- **Deterministic, one command.** Repo already do: `uv run pytest` (MockLLM, no model needed), `validate_level_json` MCP tool, `game/` free of randomness -> brand-new agent can judge own work.
- **Machine-readable feedback.** "Line 4: unknown enemy id `goblin_king`" -> agent fix own mistake. "FAILED" -> no.
- **Close loop automatically.** Check in hook after every edit, not rely on agent remember. Rules in `AGENTS.md` = suggestions model may skip; hooks always run.
- **No self-grading with tests agent can edit.** Agent under pressure "fix" failing test by weakening it. Defenses:
  - protect test files with hook / permission rule
  - review diffs touching tests
  - **independent verifier**: separate agent, no stake in result, only checks. Repo's `qa-verifier` = exactly that.
- **Git = checkpoint.** Small commits -> any agent's mess undo in one step.

**Layer 2 — context files done right:**
- **Always-loaded file short.** `AGENTS.md` / `CLAUDE.md` paid every call (N² lesson from Ex 2) -> rules + commands only.
- **Long material -> skills.** Only one-line description sit in context; body load when relevant. How `ember-content`, `level-forge` work.
- **Facts, not diary.** Memory/docs record decisions + constraints. No repeat what code / git history already say -> go stale, waste tokens.
- **Files point to checks.** "content must validate, run X" -> layer 2 = signpost to layer 1.

**Layer 3 — manager + subagents, deliberately.**

Buys:
- **Isolated context.** Subagent read 50 files, return 10-line conclusion -> manager context stay clean. Real win.
- **Parallelism** for independent work (research 3 libraries at once).
- **Specialization.** Narrow tools + narrow prompt = fewer ways go wrong (`level-designer` only level tools).

Costs:
- **Every spawn start cold**, re-read what manager knew (forgetting tax). Multi-agent run often burn several x tokens of single agent.
- **Hand-offs lossy.** Manager brief = lossy summary; errors compound across hops.
- **Coordination bugs:** two agents edit same file, contradictory instructions.

Rule of thumb: start single agent + good checks. Split off only when subtask context-heavy, parallelizable, or need restricted tools. Give each subagent **verifiable done condition** ("return when `pytest` green + level validates"), not "do your best".

**Pattern that hold up:**
```
you/manager ─► worker (narrow tools, clear brief, done = check passes)
                 │  edit ─► hook runs check ─► fix ─► repeat
                 ▼
             verifier (separate agent or plain CI, can't edit tests)
                 ▼
             git commit (checkpoint)
```
Course build each piece: harness loops (M02–M04), multi-agent (later), evals in capstone. Evals = layer 1 for prompts: change prompt/model -> eval suite tell if quality held, like pytest for code.

**Bottom line:** checks good enough any agent can tell if work correct; context files short; spawn agents to isolate context, not for own sake.

## 2026-10-12 — Real-world case where agent "forgets" but total tokens stay? How hit efficiency?

Context: `/tokens` exercise in `chat_memory.py`. `/forget` -> per-call prompt tok drop back near system-prompt size, cumulative total keep all past spend.

**Where real agents forget, total keep counting:**

1. **Context window full -> compaction (most common).** Claude Code auto-summarize old history near model limit (or manual `/compact`, `/clear`).
```
before compact: [system, 180 msgs of history .......... ] = 150k tok/call
after compact:  [system, "summary: user fixing X, tried Y"] =  8k tok/call
cumulative:     2.1M ──────────────────────────────► 2.1M (spent stays spent)
```
   Lost = detail: exact error text 40 turns ago, file mentioned once, "don't touch level_01.json". Summary keep gist, drop specifics.

2. **New session next day.** Agent start with zero history = `/forget`. Why repo has `AGENTS.md` + memory files: important facts re-injected every call -> small fixed cost per call instead of re-learn everything.

3. **Subagents.** Spawned subagent (e.g. `level-designer`) start cold, no see parent conversation -> re-read files parent already read. Its tokens still add to session total.

4. **Chatbot sliding window.** Support bot keep last N msgs. Order number given turn 1 -> gone by turn 30 -> bot ask again, or worse, make one up.

**Efficiency — cut both ways.**

Benefits:
- **Cost per call drop.** Every future call cheaper. Total ≈ N²/2 -> cutting history flatten curve from here on.
- **Faster.** Fewer prompt tok -> first token sooner. Local Ollama feel this a lot.
- **Better answers.** Models attend less to middle of very long context ("lost in the middle" / "context rot"). Short focused context often beat long noisy one.

Costs:
- **Re-discovery.** Dropped thing that matter must be found again: re-read file, re-run test, re-ask user. Pay those tokens twice.
- **Mistakes from missing detail.** Re-break thing already fixed; ignore rule given earlier because summarized away.
- **Prompt-cache loss.** APIs cache unchanged prompt prefix; cached tokens billed ~10% normal price (local engines reuse saved prompt state same way). Compaction rewrite prefix -> next call full price. Never compact = own problem: growing history -> growing bill every call.

```
analogy: CPU cache eviction
  evict (forget)   -> frees space, later accesses faster
  cache miss later -> expensive reload from "disk" (re-read files, re-ask user)
  good policy = evict what you won't need, pin what you will (memory files)
```

**Takeaways:**
- Cumulative total = sunk cost. Only tell what spent. Keep/drop decisions -> based on cost of *future* calls.
- Skill = choosing *what* forget: keep facts, rules, current goal; drop old tool output, dead ends, chit-chat. M04 (compaction) cover this. Tool results usually cut first: big + go stale.

Demo: tell Mirela your name, `/forget`, ask your name -> gone. Re-explain = new tokens on top of already-spent.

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
