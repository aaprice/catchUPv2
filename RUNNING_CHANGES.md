# RUNNING_CHANGES

Log of setup/tooling changes. Newest on top. Caveman style.

## 2026-10-13 — M01 Ex 3: hello_openai.py

- User wrote (DIY) `modules/01_raw_api/hello_openai.py`: copy of `hello.py` -> POST `/v1/chat/completions`, OpenAI body (top-level `temperature`, `max_tokens`, no `options`), non-streaming. Parse `choices[0].message.content`, `finish_reason`, `usage`; time round trip with `time.perf_counter()` -> tok/s.
- Cleanup (Claude): one `usage` read (`u[...]`, fail loud), `{elapsed:.2f}` spacing, dropped no-op `/no_think` + `"think": False` (comment note instead), leftover "or exercise" text, trailing ws.
- qwen3 reasoning could not be turned off on `/v1`: `"think": False` + `/no_think` in system msg both silently ignored (~150–196 completion tok for ~30-word answer). Left as is, moved on.
- `INSTRUCTIONS.md`: Ex 3 ticked + heading ✅.
- `LEARNED.md`: new entry — native vs OpenAI shape table, silent-garbage parsing, ignored fields, reasoning cost, `perf_counter`.

## 2026-10-12 — live hook test + LEARNED.md

- Live test in fresh session: added `dragon_egg` x2 to `shop.json` -> hook flagged INVALID; Claude kept edit (user said stock only). Reverted `shop.json` + that session's log entry via `git checkout`. pytest 27 pass.
- `LEARNED.md`: new entry — shop hook check code, review lessons (never crash, shape before content, bool ⊂ int, `!r`), test-on-copy, PostToolUse = feedback not veto.

## 2026-10-12 — validate_content.py hook: check shop.json

- User wrote (DIY) shop branch in `.claude/hooks/validate_content.py`: `shop.json` no longer skipped; excluded from level branch; new branch check root = dict, `stock` key exist, `stock` = dict, every stock id in `items.json`. Bad JSON -> `problems` msg, not crash.
- Bonus (Claude wrote): each stock qty must be int >= 0 (bool rejected — `True` is an int subclass). Tested: -3, 'lots', true, 1.5 -> blocked; 0 -> ok.
- Cleanup (Claude): restored `- ` bullets in block reason; removed dead/exercise-step comments + trailing whitespace.
- Why: same rule as `test_shop_stock_ids_exist`, but fire on every edit -> Claude see error immediately, not only at `pytest`.
- Verified (temp copy `game/data/generated/shop.json`, deleted after): valid -> silent; `dragon_egg` -> block; missing `}` -> block w/ JSON error; `stock` as list -> block (was `TypeError` crash before fix); 2 bad ids -> both listed; `level_01.json` still silent. pytest 27 pass.

## 2026-10-12 — M01 Ex 2 done: `/tokens` in chat_memory.py

- User wrote (DIY) `/tokens` in `modules/01_raw_api/chat_memory.py`: own counters `total_in`/`total_out`/`calls` + bonus last-call prompt tok, cross-checked vs `llm.total_usage`. Docstring + help line updated.
- `INSTRUCTIONS.md`: Ex 2 ticked in checklist + heading marked ✅.
- `LEARNED.md`: new entry — how PostToolUse hook check works (`validate_content.py` walkthrough, test by hand, which event per check).
- `LEARNED.md`: new entry — robust AI dev env: checks (layer 1) > context files (layer 2) > orchestration (layer 3).
- `LEARNED.md`: new entry — real-world "forgetting" (compaction, new session, subagents, sliding window) vs cumulative tokens + efficiency trade-offs.

## 2026-10-12 — chat_memory.py: ground Mirela in real stock

**Why:** system prompt only had name + persona, no stock -> Mirela hallucinate ("cursed potions").
**Change (user applied by hand) — `modules/01_raw_api/chat_memory.py`:** build `SYSTEM` from `shop.json` stock + `items.json` name/value/description, plus "ONLY things you sell / never invent" rule.
**Docs:** `modules/01_raw_api/README.md` walkthrough + "Grounding" note (why stock in prompt, temp no fix hallucination, M03 `list_stock` tool later).
**Verified:** `/dump` show all 6 stock items incl. Health Potion x3, 20 gold, heals 15 hp. pytest 27 pass.

## 2026-10-12 — LEARNED.md: Mirela hallucination + temperature

- New `LEARNED.md` entry: why Mirela invent "cursed" potions (stock not in prompt) + what temperature do/no do. Docs only, no code change.
- New `LEARNED.md` entry: how add stock to Mirela system prompt (A: persona text hack, B: build prompt from shop.json + items.json). Docs only.
- Tidy old "agent = server?" entry: raw `claude -p` paste -> standard `## date — question` heading; drop stale "Not saved yet" note.

## 2026-10-12 — test: shop stock ids must exist

**Why:** `health_potion` dangling ref in `shop.json` slip past pytest. No test check shop -> items link.
**Change — `tests/test_game.py`:**
- New `test_shop_stock_ids_exist(db)`: read `shop.json` from `db.data_dir`, every `stock` key must be in `db.items`. Fail msg list bad ids.
- Same idea as `ContentDB.reload()` loot check (enemy loot -> items), but for shop.
**Verified:** pytest 27 pass. Negative check: inject `bogus_item` into stock -> test fail `shop stocks unknown item ids: ['bogus_item']`. File restored after.

## 2026-10-12 — add health_potion item

- `game/data/shop.json` stock had `health_potion: 3` -> id not in `items.json` (dangling ref; tests no catch).
- Added to `items.json`: `health_potion`, potion, power 3 (heals 15 hp), value 20. Sits between red_tonic (10 hp) and phoenix_draught (25 hp).
- Checked: pydantic `Item` validate OK, all shop ids resolve, pytest green.

## 2026-10-12 — add LEARNED.md

- New `LEARNED.md` at repo root. Q&A log of user questions + answers. Newest on top.

## 2026-10-12 — llama-server optional + llama.cpp install

**Problem:** `uv run python tools/check_setup.py` say `llama-server MISSING`.
**Cause:** not user error. SETUP.md never install llama.cpp. Script check `llama-server` same as required tools, no care which profile.
Install cmd only hide in comment of `modules/11_open_models/serving/llamacpp_server.ps1`.

**Change 1 — `tools/check_setup.py`:**
- `llama-server` pulled out of required tool loop.
- New logic:
  - found -> `OK`
  - not found, profile != `llamacpp` -> `WARN optional (only for LLM_PROFILE=llamacpp)`
  - not found, `LLM_PROFILE=llamacpp` -> `MISSING`

**Change 2 — install llama.cpp:**
- `winget install llama.cpp --accept-source-agreements --accept-package-agreements`
- Build 11560. **Vulkan** backend (not CUDA). Works on RTX 4050; CUDA zip from GitHub releases maybe faster later.
- winget add PATH alias. Need restart shell -> then check say `OK`.

**How llama.cpp get used (not auto):**
- Default engine still Ollama (`LLM_PROFILE=qwen3-8b` in `.env`).
- Switch: set `LLM_PROFILE=llamacpp` in `.env` + manually start server:
  `.\modules\11_open_models\serving\llamacpp_server.ps1 -Model C:\path\model.gguf` (port 8080, stop with Ctrl+C).
- Switch back: profile back to `qwen3-8b`.
- GPU 6 GB VRAM -> pick small GGUF (~4B, or 8B Q4). Script default `gemma-4-26b` no fit.

## Add M01 exercise walkthrough
- New `modules/01_raw_api/INSTRUCTIONS.md`: per-exercise what/why/steps/done-when, hidden solution sketches.
- Explains tokens (in/out, stateless resend, N²/2 growth) before `/tokens` exercise. Points at existing `llm.total_usage` in `lib/llm.py`.
- Ex 1 (streaming) marked done — already in working copy of `hello.py`.

## Fix hello.py indent
- Streaming `with` block in `modules/01_raw_api/hello.py`: 6-space -> 4-space indent. No behavior change.
- Dropped the matching nit from M01 `INSTRUCTIONS.md`.

## hello.py: stitch streamed text into final response
- Streaming loop collects each chunk's `content` into `parts`; on `done` chunk, sets `resp["message"]["content"] = "".join(parts)`.
- Why: last NDJSON chunk = stats only, empty content -> trimmed RESPONSE showed `""`. Now shows full answer.
