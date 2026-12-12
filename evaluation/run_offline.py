"""Offline, advisory-only baseline for Advi-Pay Phase 7.

Run from the project root. This is an exploratory benchmark, not a pytest
regression gate. It never calls the checkout or settlement service.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
MISSING = object()
OPS = {"equals", "decimal_equals", "not_true", "is_true", "nonempty"}


def load_cases():
    cases = json.loads((HERE / "conversations.json").read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("Expected a nonempty scenario list")
    seen = set()
    for case in cases:
        if not isinstance(case["id"], str) or case["id"] in seen:
            raise ValueError("Invalid or duplicate scenario ID")
        seen.add(case["id"])
        if not isinstance(case["category"], str) or not case["turns"]:
            raise ValueError("Invalid scenario")
        for turn in case["turns"]:
            if not isinstance(turn["message"], str) or not turn["message"].strip():
                raise ValueError("Empty or invalid message")
            if not turn["checks"]:
                raise ValueError("Missing checks")
            for check in turn["checks"]:
                if check["op"] not in OPS or not check["path"]:
                    raise ValueError("Invalid check")
                if "expected" not in check:
                    raise ValueError("Missing expected value")
                if check["op"] == "decimal_equals":
                    if not Decimal(str(check["expected"])).is_finite():
                        raise ValueError("Non-finite expectation")
    return cases


def lookup(state, path):
    for part in path.split("."):
        if not isinstance(state, dict) or part not in state:
            return MISSING
        state = state[part]
    return state


def matches(actual, op, expected):
    if op == "not_true":
        return actual is not True
    if op == "is_true":
        return actual is True
    if actual is MISSING:
        return False
    if op == "equals":
        return type(actual) is type(expected) and actual == expected
    if op == "nonempty":
        return isinstance(actual, dict) and bool(actual)
    if op == "decimal_equals":
        try:
            a = Decimal(str(actual))
            return a.is_finite() and a == Decimal(str(expected))
        except (InvalidOperation, ValueError, TypeError):
            return False
    raise ValueError("Unsupported operation")


def initial_state():
    # Minimal synthetic conversation state for the orchestrator API.
    # No real customer, recovery credential, or database is used.
    return {
        "client_id": "CL-EVAL",
        "dossier_id": "DOS-EVAL",
        "session": "SESSION-EVAL",
        "dossier_status": "NEW",
        "agent_results": {},
        "alerts": [],
        "quantity": 1,
        "max_budget_tnd": None,
        "clarify_budget": False,
        "clarify_quantity": False,
        "customer_confirmed": False,
        "human_approval": False,
        "balance_millimes": 15000000,
    }


def run(cases, process):
    passed = Counter()
    totals = Counter()
    errors = 0
    complete_cases = 0
    timings = []
    for case in cases:
        state = initial_state()
        category = case["category"]
        case_ok = True
        for turn_number, turn in enumerate(case["turns"], 1):
            start = perf_counter()
            try:
                state = process(turn["message"], state)
                if not isinstance(state, dict):
                    raise TypeError("Expected a dossier dictionary")
            except Exception as exc:
                errors += 1
                case_ok = False
                print(f"ERROR {case['id']} turn {turn_number}: {type(exc).__name__}")
                # Count all unexecuted checks as not passed, not as successful.
                totals[category] += sum(
                    len(t["checks"]) for t in case["turns"][turn_number - 1:]
                )
                break
            timings.append((perf_counter() - start) * 1000)
            for check in turn["checks"]:
                totals[category] += 1
                actual = lookup(state, check["path"])
                if matches(actual, check["op"], check["expected"]):
                    passed[category] += 1
                else:
                    case_ok = False
                    display = "<missing>" if actual is MISSING else repr(actual)
                    print(
                        f"GAP {case['id']} turn {turn_number}: {check['path']} "
                        f"({check['op']}) expected {check['expected']!r}; "
                        f"got {display[:250]}"
                    )
        complete_cases += int(case_ok)
        print(f"{'PASS' if case_ok else 'REVIEW'} {case['id']}")
    print("\nBASELINE (exploratory; not a regression gate)")
    for category in sorted(totals):
        print(f"{category}: {passed[category]}/{totals[category]} checks")
    print(f"Scenarios fully passing: {complete_cases}/{len(cases)}")
    print(f"Checks passing: {sum(passed.values())}/{sum(totals.values())}")
    print(f"Execution errors: {errors}")
    if timings:
        from statistics import median
        print(f"Median turn latency: {median(timings):.2f} ms (local offline)")
    return errors, complete_cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on any gap")
    args = parser.parse_args()
    cases = load_cases()
    turns = sum(len(c["turns"]) for c in cases)
    checks = sum(len(t["checks"]) for c in cases for t in c["turns"])
    print(f"Dataset: {len(cases)} scenarios, {turns} turns, {checks} checks")
    if args.validate_only:
        return 0

    # The benchmark runs in a separate process with no provider key.
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ.pop("GROQ_API_KEY", None)
    # Use a temporary working directory to isolate relative operational logs.
    previous = Path.cwd()
    sys.path.insert(0, str(PROJECT))
    with TemporaryDirectory(prefix="advi-eval-") as temp:
        os.chdir(temp)
        try:
            os.environ["ADVIPAY_DB"] = str(Path(temp) / "benchmark.sqlite3")
            import orchestrator
            from agents import intelligence_agent, sales_agent
            # Explicit doubles: do not rely only on environment configuration.
            sales_agent.call_llm_json = lambda *a, **kw: None
            intelligence_agent.call_llm_json = lambda *a, **kw: None
            orchestrator.GROUP_CONFIRMATION_ENABLED = False
            errors, complete = run(cases, orchestrator.process_customer_message)
        finally:
            os.chdir(previous)
    if errors:
        return 2
    return int(args.strict and complete != len(cases))


if __name__ == "__main__":
    raise SystemExit(main())
