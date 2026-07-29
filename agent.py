"""
agent.py
--------
This is the "brain" of the Ops Agent: it takes a natural-language
instruction and decides which tools to call, in what order, using
the outputs of one tool as input to the next.

Two planning modes are supported:

1. LLM planning (real agentic reasoning) — if an ANTHROPIC_API_KEY
   is set in the environment, the agent asks Claude to read the
   instruction and return a JSON plan (list of steps). This is the
   "real" agent behavior described in the job description.

2. Rule-based fallback planning — if no API key is present, a
   lightweight keyword-based planner decomposes the instruction so
   the whole pipeline still runs end-to-end and is demoable without
   any paid API access.

Either way, execution flows through the same orchestrator, so the
tool-calling / multi-step execution logic is identical regardless of
which planner produced the plan. This mirrors how real agent
frameworks separate "planning" from "execution."
"""

import json
import os
from typing import Any, Dict, List

from tools import validate_data, analyze_data, format_report, notify

AVAILABLE_TOOLS = ["validate_data", "analyze_data", "format_report", "notify"]


def _rule_based_plan(instruction: str) -> List[str]:
    """
    Simple keyword-driven planner. Always includes validate_data as the
    first step if data is mentioned, and appends analyze/format/notify
    based on words in the instruction. This is intentionally transparent
    (no black-box magic) so it's easy to explain in an interview.
    """
    instruction_lower = instruction.lower()
    plan = []

    def mentioned_positively(keywords: List[str]) -> bool:
        """
        Returns True only if a keyword appears AND isn't immediately
        preceded by a negation word within a few tokens (handles cases
        like "no need to notify anyone" or "don't email this").
        """
        negations = {"no", "not", "don't", "dont", "never", "without", "skip"}
        words = instruction_lower.replace(",", " ").replace(".", " ").split()
        for i, word in enumerate(words):
            for kw in keywords:
                if kw in word:
                    window = words[max(0, i - 3):i]
                    if not any(neg in window for neg in negations):
                        return True
        return False

    if mentioned_positively(["check", "validate", "error", "clean", "data"]):
        plan.append("validate_data")

    if mentioned_positively(["analyze", "stats", "average", "summary", "summarize"]):
        plan.append("analyze_data")

    # A report is nearly always useful once we have any results
    plan.append("format_report")

    if mentioned_positively(["email", "notify", "send", "slack", "message", "alert"]):
        plan.append("notify")

    # de-duplicate while preserving order
    seen = set()
    ordered_plan = []
    for step in plan:
        if step not in seen:
            ordered_plan.append(step)
            seen.add(step)
    return ordered_plan


def _llm_plan(instruction: str) -> List[str]:
    """
    Uses the Anthropic API to have Claude actually reason about the
    instruction and produce a plan. Falls back to rule-based planning
    if the API call fails for any reason (missing key, network, etc.)
    so the demo never breaks.
    """
    try:
        import anthropic
        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

        system_prompt = (
            "You are a planning module for an operations automation agent. "
            f"Available tools, in typical execution order: {AVAILABLE_TOOLS}. "
            "Given a user instruction, return ONLY a JSON array of tool names "
            "(a subset of the available tools, in the order they should run). "
            "No prose, no explanation, just the JSON array."
        )

        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=200,
            system=system_prompt,
            messages=[{"role": "user", "content": instruction}],
        )
        text = response.content[0].text.strip()
        text = text.replace("```json", "").replace("```", "").strip()
        plan = json.loads(text)
        plan = [step for step in plan if step in AVAILABLE_TOOLS]
        return plan if plan else _rule_based_plan(instruction)
    except Exception:
        return _rule_based_plan(instruction)


def plan(instruction: str) -> Dict[str, Any]:
    """
    Produces an execution plan for the given instruction, using the LLM
    planner if credentials are available, otherwise the rule-based one.
    """
    use_llm = bool(os.environ.get("ANTHROPIC_API_KEY"))
    steps = _llm_plan(instruction) if use_llm else _rule_based_plan(instruction)
    return {
        "instruction": instruction,
        "planner_used": "llm" if use_llm else "rule_based",
        "steps": steps,
    }


def execute(instruction: str, csv_path: str, notify_channel: str = "email",
            notify_recipient: str = "manager@example.com") -> Dict[str, Any]:
    """
    The orchestrator: runs plan() to get a step list, then executes each
    step in order, threading outputs from one tool into the next. This is
    the "multi-agent workflow" — each tool is effectively its own small
    agent responsible for one job, and this function is the coordinator.
    """
    execution_plan = plan(instruction)
    steps = execution_plan["steps"]

    results: Dict[str, Any] = {}
    trace: List[Dict[str, Any]] = []

    validation = {}
    analysis = {}
    report = {}

    for step in steps:
        if step == "validate_data":
            validation = validate_data(csv_path)
            results["validate_data"] = validation
        elif step == "analyze_data":
            analysis = analyze_data(csv_path)
            results["analyze_data"] = analysis
        elif step == "format_report":
            report = format_report(instruction, validation or {"status": "skipped"},
                                    analysis or {"status": "skipped"})
            results["format_report"] = report
        elif step == "notify":
            report_text = report.get("report_markdown", "No report was generated.")
            notify_result = notify(notify_channel, notify_recipient, report_text)
            results["notify"] = notify_result

        trace.append({"step": step, "status": results.get(step, {}).get("status", "unknown")})

    return {
        "execution_plan": execution_plan,
        "trace": trace,
        "results": results,
    }
