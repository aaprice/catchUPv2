# LEARNED

Q&A log of things asked while learning. Newest on top. Caveman style.
Entry format: `## YYYY-MM-DD — <question>` then answer (full explanation, code/ASCII ok).

claude -p "so it really is, an 'agent' is on my computer as a server of sorts or housed by a server and then i'm making api uplaods to that agent to get responses back, add response to the newly created LEARNED.md"
Not quite. You have it backwards: the agent is a **client** running on your PC, and the **model** is the server.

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

**Not saved yet:** I tried to add this to `LEARNED.md` and a one-line note to `RUNNING_CHANGES.md`, but write permission for both files was declined, so neither was changed. If you approve the writes, I'll add the full entry, newest on top.

