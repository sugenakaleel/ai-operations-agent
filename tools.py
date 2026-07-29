"""
tools.py
--------
Each function here is a "tool" the orchestrator agent can call.
Each tool is self-contained, takes structured input, and returns
a structured result dict — this is the pattern real agent frameworks
(LangChain, AutoGen, CrewAI) use under the hood, just without the
extra framework weight.

Tools included:
  - validate_data   : checks a CSV for structural / data-quality issues
  - analyze_data     : produces quick descriptive stats
  - format_report    : turns raw results into a clean markdown report
  - notify           : mock "send" step (email/Slack/etc.) — logs instead
                        of actually sending, so it's safe to demo
"""

import csv
import json
import os
from datetime import datetime
from typing import Any, Dict, List


def validate_data(csv_path: str) -> Dict[str, Any]:
    """
    Checks a CSV file for common data-quality problems:
    missing values, duplicate rows, and inconsistent column counts.
    Returns a structured result the next tool can consume.
    """
    if not os.path.exists(csv_path):
        return {"tool": "validate_data", "status": "error", "error": f"File not found: {csv_path}"}

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)

    if not rows:
        return {"tool": "validate_data", "status": "error", "error": "File is empty"}

    header, data_rows = rows[0], rows[1:]
    col_count = len(header)

    missing_value_rows = []
    malformed_rows = []
    seen = set()
    duplicate_rows = []

    for i, row in enumerate(data_rows, start=2):  # start=2: row 1 is header
        if len(row) != col_count:
            malformed_rows.append(i)
            continue
        if any(cell.strip() == "" for cell in row):
            missing_value_rows.append(i)
        row_key = tuple(row)
        if row_key in seen:
            duplicate_rows.append(i)
        seen.add(row_key)

    issues = {
        "missing_values": missing_value_rows,
        "malformed_rows": malformed_rows,
        "duplicate_rows": duplicate_rows,
    }
    total_issues = sum(len(v) for v in issues.values())

    return {
        "tool": "validate_data",
        "status": "ok",
        "row_count": len(data_rows),
        "column_count": col_count,
        "columns": header,
        "issues": issues,
        "total_issues": total_issues,
        "is_clean": total_issues == 0,
    }


def analyze_data(csv_path: str) -> Dict[str, Any]:
    """
    Produces quick descriptive stats for numeric columns using pandas
    if available, otherwise falls back to a pure-Python pass.

    Fix: coerces columns to numeric where possible instead of only
    trusting pandas' inferred dtype. A single bad cell (e.g. from a
    malformed row) used to knock an entire column out of "numeric" —
    now we coerce with errors="coerce" (bad cells become NaN and are
    excluded from the stats) so mostly-numeric columns still get
    analyzed. Also reports *why* no stats were produced, instead of
    a generic message.
    """
    try:
        import pandas as pd
    except ImportError:
        return {
            "tool": "analyze_data",
            "status": "ok",
            "engine": "fallback",
            "note": "pandas is not installed — run 'pip install pandas' to enable numeric stats",
        }

    df = pd.read_csv(csv_path)

    numeric_cols = []
    stats = {}
    skipped_cols = {}

    for col in df.columns:
        # Try to coerce every column to numeric; bad cells become NaN
        coerced = pd.to_numeric(df[col], errors="coerce")
        valid_count = coerced.notna().sum()
        total_count = len(coerced)

        if valid_count == 0:
            # Genuinely non-numeric column (e.g. names, categories)
            continue

        if valid_count < total_count:
            # Partially numeric — still report stats, but flag it
            skipped_cols[col] = f"{total_count - valid_count} non-numeric value(s) ignored"

        numeric_cols.append(col)
        stats[col] = {
            "mean": round(float(coerced.mean()), 2),
            "min": float(coerced.min()),
            "max": float(coerced.max()),
        }

    result = {
        "tool": "analyze_data",
        "status": "ok",
        "engine": "pandas",
        "numeric_columns": numeric_cols,
        "stats": stats,
    }

    if skipped_cols:
        result["warnings"] = skipped_cols

    if not numeric_cols:
        result["note"] = "No columns contained any numeric values"

    return result


def format_report(instruction: str, validation: Dict[str, Any], analysis: Dict[str, Any]) -> Dict[str, Any]:
    """
    Combines tool outputs into one clean markdown report a human
    (or an email/Slack message) can read directly.
    """
    lines: List[str] = []
    lines.append(f"# Ops Agent Report")
    lines.append(f"*Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}*")
    lines.append("")
    lines.append(f"**Instruction received:** {instruction}")
    lines.append("")

    lines.append("## Data Validation")
    if validation.get("status") == "error":
        lines.append(f"⚠️ {validation.get('error')}")
    else:
        lines.append(f"- Rows checked: {validation['row_count']}")
        lines.append(f"- Columns: {', '.join(validation['columns'])}")
        lines.append(f"- Total issues found: {validation['total_issues']}")
        for issue_type, rows in validation["issues"].items():
            if rows:
                lines.append(f"  - {issue_type.replace('_', ' ').title()}: rows {rows}")
        lines.append(f"- Clean: {'Yes' if validation['is_clean'] else 'No'}")

    lines.append("")
    lines.append("## Quick Stats")
    if analysis.get("engine") == "fallback":
        lines.append(f"- {analysis.get('note', 'pandas unavailable')}")
    elif analysis.get("stats"):
        for col, s in analysis["stats"].items():
            lines.append(f"- **{col}**: mean={s['mean']}, min={s['min']}, max={s['max']}")
        if analysis.get("warnings"):
            for col, msg in analysis["warnings"].items():
                lines.append(f"  ⚠️ {col}: {msg}")
    else:
        lines.append(f"- {analysis.get('note', 'No numeric columns found')}")

    report_md = "\n".join(lines)
    return {"tool": "format_report", "status": "ok", "report_markdown": report_md}


def notify(channel: str, recipient: str, report_markdown: str, log_path: str = "notifications.log") -> Dict[str, Any]:
    """
    Mock notification tool. Doesn't actually send anything externally —
    it logs what *would* be sent, so this is safe to run and demo without
    any real email/Slack credentials.
    """
    entry = {
        "timestamp": datetime.now().isoformat(),
        "channel": channel,
        "recipient": recipient,
        "preview": report_markdown[:200],
    }
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    return {
        "tool": "notify",
        "status": "ok",
        "message": f"[MOCK] Would send report via {channel} to {recipient}",
        "logged_to": log_path,
    }