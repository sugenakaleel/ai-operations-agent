"""
main.py
-------
Demo entry point. Run this to see the full agent pipeline execute
against sample_data.csv.

Usage:
    python main.py
    python main.py "Check this data for errors and email a summary to the ops team"
"""

import json
import sys

from agent import execute


def main():
    instruction = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "Check this data for errors, summarize it, and email the results to the ops team"
    )
    csv_path = "sample_data.csv"

    print(f"\nInstruction: {instruction}\n")
    print("Running Ops Agent...\n")

    output = execute(instruction, csv_path)

    print(f"Planner used: {output['execution_plan']['planner_used']}")
    print(f"Steps planned: {output['execution_plan']['steps']}\n")

    print("--- Execution Trace ---")
    for step in output["trace"]:
        print(f"  [{step['status'].upper()}] {step['step']}")

    print("\n--- Final Report ---\n")
    report = output["results"].get("format_report", {}).get("report_markdown")
    if report:
        print(report)

    if "notify" in output["results"]:
        print("\n--- Notification ---")
        print(output["results"]["notify"]["message"])

    # Save the full structured output for inspection / demo purposes
    with open("last_run_output.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print("\n(Full structured output saved to last_run_output.json)")


if __name__ == "__main__":
    main()
