"""
Measure cover letter quality on a fixed set of invented jobs and CVs.

    python -m app.benchmarks.evaluate_letters                    # local model
    python -m app.benchmarks.evaluate_letters --provider groq --judge
    python -m app.benchmarks.evaluate_letters --compare evaluation/baselines/x.json

The set contains no real people. Reports hold scores only, never letter text.
"""

import argparse
import asyncio
import json
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.cover_letter.fact_check import (
    correction_prompt,
    find_unsupported_facts,
)
from app.services.cover_letter.job_brief import create_job_brief
from app.services.cover_letter.letter_judge import CRITERIA, judge_letters
from app.services.cover_letter.letter_prompt import build_letter_prompt
from app.services.cover_letter.llm_service import LLMService
from app.services.cover_letter.quality_checks import check_letter
from app.services.cover_letter.style_guide import LETTER_WORDS, LOCAL_LETTER_WORDS
from app.services.platform.agents import create_writing_agent
from app.services.platform.llm_provider_service import llm_provider_service

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "evaluation"


def load_cases(languages: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    cases = json.loads((EVALUATION_DIR / "cases.json").read_text(encoding="utf-8"))
    return [c for c in cases if not languages or c["language"] in languages]


def get_config(provider: str) -> Dict[str, Any]:
    """Return the configuration of Ollama or of a configured remote provider."""
    if provider == "ollama":
        return llm_provider_service.get_ollama_config()
    candidates = llm_provider_service.get_failover_chain()
    nvidia = llm_provider_service.get_nvidia_config()
    for config in [*candidates, *([nvidia] if nvidia else [])]:
        if config["name"] == provider:
            return config
    raise SystemExit(f"Provider '{provider}' is not configured")


async def evaluate_case(
    case: Dict[str, Any],
    config: Dict[str, Any],
    judge: Optional[Dict[str, Any]],
    use_brief: bool = False,
    correct_facts: bool = False,
) -> Dict[str, Any]:
    """Write one letter and return its scores."""
    is_remote = config["name"] != "ollama"
    row: Dict[str, Any] = {"id": case["id"], "language": case["language"]}
    known = [case["job_title"], case["company"], case["job_description"], case["cv"]]
    brief = None
    if use_brief:
        start = time.perf_counter()
        try:
            brief = await create_job_brief(case["job_description"], case["cv"], config)
        except Exception as e:
            row["brief_error"] = type(e).__name__
        row["brief_seconds"] = round(time.perf_counter() - start, 1)
    try:
        agent = create_writing_agent(
            config["model_1"],
            is_remote=is_remote,
            provider_config=config if is_remote else None,
        )
        prompt = build_letter_prompt(
            job_title=case["job_title"],
            company=case["company"],
            job_description=case["job_description"],
            requirements=[],
            context_text=case["cv"],
            language=case["language"],
            is_remote=is_remote,
            brief=brief,
        )
        result = await agent.run(prompt)
        body = LLMService.clean_model_output(result.output)
        unsupported = find_unsupported_facts(body, known)
        if unsupported and correct_facts:
            second = await agent.run(correction_prompt(prompt, unsupported))
            second_body = LLMService.clean_model_output(second.output)
            remaining = find_unsupported_facts(second_body, known)
            if len(remaining) < len(unsupported):
                result, body, unsupported = second, second_body, remaining
        words = LETTER_WORDS if is_remote else LOCAL_LETTER_WORDS
        issues = check_letter(body, case["language"], case["company"], words)
        if result.response.finish_reason == "length":
            row["issues"] = ["incomplete"]
        else:
            row["issues"] = [issue.code for issue in issues]
        if unsupported:
            row["issues"].append("unsupported_fact")
        row["words"] = len(body.split())
    except Exception as e:
        return {**row, "error": type(e).__name__}

    if judge:
        try:
            score = (
                await judge_letters([body], case["job_description"], case["cv"], judge)
            )[0]
            row["scores"] = {name: getattr(score, name) for name in CRITERIA}
        except Exception as e:
            row["judge_error"] = type(e).__name__
    return row


def summarize(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Aggregate the results per language and overall."""
    groups = {"all": rows}
    for row in rows:
        groups.setdefault(row["language"], []).append(row)

    summary = {}
    for name, group in groups.items():
        written = [r for r in group if "error" not in r]
        scored = [r["scores"] for r in written if "scores" in r]
        issues = Counter(code for r in written for code in r["issues"])
        summary[name] = {
            "cases": len(group),
            "errors": len(group) - len(written),
            "passed": sum(not r["issues"] for r in written),
            "issues": dict(sorted(issues.items())),
            "judged": len(scored),
            "scores": {
                key: round(statistics.mean(s[key] for s in scored), 2)
                for key in CRITERIA
                if scored
            },
        }
    return summary


def format_report(
    summary: Dict[str, Dict[str, Any]],
    baseline: Optional[Dict[str, Dict[str, Any]]] = None,
) -> str:
    """Return a table, with the change against a baseline in brackets."""
    lines = [f"{'group':<10}{'passed':<16}" + "".join(f"{c:<16}" for c in CRITERIA)]
    for name, data in summary.items():
        before = (baseline or {}).get(name)
        passed = f"{data['passed']}/{data['cases']}"
        if before:
            passed += f" ({data['passed'] - before['passed']:+d})"
        line = f"{name:<10}{passed:<16}"
        for key in CRITERIA:
            value = data["scores"].get(key)
            cell = "-" if value is None else f"{value:.2f}"
            if value is not None and before and key in before["scores"]:
                cell += f" ({value - before['scores'][key]:+.2f})"
            line += f"{cell:<16}"
        lines.append(line.rstrip())
    for name, data in summary.items():
        if data["issues"] or data["errors"]:
            lines.append(f"{name} issues: {data['issues']}, errors: {data['errors']}")
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> Dict[str, Any]:
    config = get_config(args.provider)
    if args.model:
        config = {**config, "model_1": args.model}
    judge = get_config(args.judge_provider or args.provider) if args.judge else None
    slots = asyncio.Semaphore(args.parallel)

    async def limited(case: Dict[str, Any]) -> Dict[str, Any]:
        async with slots:
            return await evaluate_case(
                case, config, judge, args.brief, args.correct_facts
            )

    cases = load_cases(args.language)
    rows = await asyncio.gather(*(limited(case) for case in cases))
    return {
        "provider": config["name"],
        "model": config["model_1"],
        "judge": judge["model_1"] if judge else None,
        "summary": summarize(list(rows)),
        "cases": list(rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--provider", default="ollama")
    parser.add_argument("--model", help="override the provider's first model")
    parser.add_argument("--language", action="append", help="can be repeated")
    parser.add_argument("--brief", action="store_true", help="match job and CV first")
    parser.add_argument(
        "--correct-facts", action="store_true", help="rewrite unsupported claims once"
    )
    parser.add_argument("--judge", action="store_true", help="also score with an LLM")
    parser.add_argument("--judge-provider", help="default: same as --provider")
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--save", type=Path, help="write the report to a JSON file")
    parser.add_argument("--compare", type=Path, help="compare with a saved report")
    args = parser.parse_args()

    report = asyncio.run(run(args))
    baseline = json.loads(args.compare.read_text()) if args.compare else None
    print(f"\nModel: {report['model']}  Judge: {report['judge'] or 'off'}")
    if baseline:
        print(f"Baseline: {baseline['model']}  Judge: {baseline['judge'] or 'off'}")
    print(format_report(report["summary"], baseline and baseline["summary"]))
    if args.save:
        args.save.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
