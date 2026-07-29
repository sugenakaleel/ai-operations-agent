# Ops Agent — Multi-Step Task Automation Agent

A small agentic system that takes a natural-language instruction, breaks it
into sub-tasks, and executes them by calling specialized tools in sequence —
e.g. *"Check this data for errors and email a summary"* becomes:

```
validate_data → analyze_data → format_report → notify
```

This mirrors real-world agentic workflow automation: one instruction,
decomposed into a plan, executed by coordinating multiple single-purpose
tools (each of which behaves like its own small agent).

## Why this project

Built to demonstrate the core skills behind an AI Agent Developer role:
agentic workflows, multi-step task decomposition, and tool orchestration —
without hiding behind a heavy framework. The planning/execution split here
is the same pattern LangChain, CrewAI, and AutoGen implement; this version
makes that pattern explicit and readable end-to-end in ~250 lines of code.

## Architecture

```
Instruction (natural language)
        │
        ▼
   ┌─────────┐      picks which tools to run, in what order
   │ Planner │  ──►  (LLM-based if ANTHROPIC_API_KEY is set,
   └─────────┘       otherwise a transparent rule-based fallback)
        │
        ▼
   ┌──────────────┐
   │ Orchestrator │  runs each planned step, threading output
   └──────────────┘  from one tool into the next
        │
        ├──► validate_data()   — checks CSV for missing values,
        │                        duplicates, malformed rows
        ├──► analyze_data()    — computes quick numeric stats
        ├──► format_report()   — combines results into a markdown report
        └──► notify()          — mock "send" step (logs instead of
                                  actually emailing/Slacking — safe to
                                  demo with no real credentials)
```

### Two planning modes

1. **LLM planning** — if `ANTHROPIC_API_KEY` is set, the agent asks Claude
   to read the instruction and return a JSON list of tool names to run, in
   order. This is genuine agentic reasoning: the plan isn't hardcoded, it's
   inferred from what you actually asked for.
2. **Rule-based fallback** — if no API key is present (or the API call
   fails for any reason), a transparent keyword-based planner takes over,
   including basic negation handling (e.g. *"no need to notify"* correctly
   skips the notify step instead of triggering on the word "notify"). This
   means the whole pipeline runs end-to-end with **zero cost and zero
   external dependencies**, which made it possible to build and fully test
   in one sitting.

Both planners feed the exact same orchestrator/execution code, so the
"multi-agent workflow" logic is identical either way — only the plan's
origin changes.

## Running it

No install required for the default (rule-based) mode:

```bash
python main.py
python main.py "Just validate the data, don't notify anyone"
```

Optional — enable LLM planning:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=your_key_here
python main.py "Check this data for errors and email a summary"
```

Optional — enable richer numeric stats:

```bash
pip install pandas
```

## Example output

Running against `sample_data.csv` (which has intentional issues: a missing
value, a duplicate row, and a malformed row) produces:

```
Planner used: rule_based
Steps planned: ['validate_data', 'analyze_data', 'format_report', 'notify']

--- Execution Trace ---
  [OK] validate_data
  [OK] analyze_data
  [OK] format_report
  [OK] notify

--- Final Report ---
# Ops Agent Report
**Instruction received:** Check this data for errors, summarize it, and email the results to the ops team

## Data Validation
- Rows checked: 7
- Total issues found: 3
  - Missing Values: rows [3]
  - Malformed Rows: rows [8]
  - Duplicate Rows: rows [5]
- Clean: No

## Quick Stats
- order_id: mean=1003.43, min=1001.0, max=1006.0
- amount: mean=325.67, min=45.0, max=999.0

--- Notification ---
[MOCK] Would send report via email to manager@example.com
```

## Files

| File | Purpose |
|---|---|
| `agent.py` | Planner + orchestrator: decides which tools to call and in what order |
| `tools.py` | The four individual tools (validate, analyze, format, notify) |
| `main.py` | CLI entry point / demo runner |
| `sample_data.csv` | Sample input with intentional data-quality issues |

## What's honestly *not* here (and would be next)

- No real vector database / RAG — this project is intentionally scoped to
  the "multi-step automation agent" pattern, not document Q&A.
- `notify()` is mocked on purpose — no real email/Slack credentials are
  wired in, so this is safe to run and demo anywhere.
- The LLM planner has a graceful fallback but hasn't been tested against
  a live API key in this environment — the rule-based path is what's been
  fully verified end-to-end.

## Possible extensions

- Add a `flag_anomalies` tool that uses a simple statistical threshold
  (e.g. z-score) to flag outlier rows, not just structural issues
- Swap the mock `notify()` for a real integration (SMTP, Slack webhook)
  behind a feature flag
- Add a second LLM call that explains *why* the plan looks the way it
  does, for a transparent "reasoning trace" in the report
