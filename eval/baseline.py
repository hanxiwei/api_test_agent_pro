from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from lang_agent.core.config import VerifySettings, load_settings  # noqa: E402
from eval.runner import (  # noqa: E402
    _load_cases,
    _run_case_once,
    _start_mock,
    _stop_mock,
)


def _aggregate(trials: list[dict]) -> dict:
    total = len(trials)
    passed = sum(1 for t in trials if t.get("passed"))
    healed = sum(1 for t in trials if t.get("tests_passed"))
    rounds = [t.get("rounds", 0) for t in trials if isinstance(t.get("rounds"), int)]
    return {
        "trials": total,
        "passed": passed,
        "pass_rate": (passed / total) if total else 0.0,
        "healed": healed,
        "heal_rate": (healed / total) if total else 0.0,
        "avg_rounds": (sum(rounds) / len(rounds)) if rounds else 0.0,
    }


def _run_config(case: dict, settings, golden_dir: Path, runs_dir: Path, pass_k: int) -> dict:
    trials = []
    for trial in range(pass_k):
        try:
            trials.append(_run_case_once(case, settings, golden_dir, runs_dir, trial))
        except Exception as exc:  # noqa: BLE001
            trials.append({"trial": trial, "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    return _aggregate(trials)


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent 消融 baseline 对比（评审 on/off）")
    parser.add_argument("--cases", default="eval/cases.yaml")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--suite", default="repair")
    parser.add_argument("--pass-k", type=int, default=1)
    parser.add_argument("--out", default="eval/runs/baseline_summary.json")
    parser.add_argument("--report", default="eval/runs/baseline_report.md")
    parser.add_argument("--no-mock", dest="with_mock", action="store_false", default=True)
    args = parser.parse_args()

    cases_path = PROJECT_ROOT / args.cases
    cases_data = _load_cases(cases_path)
    golden_dir = PROJECT_ROOT / cases_data.get("golden_dir", "generated_tests")
    cases = [c for c in cases_data["cases"] if c.get("suite") == args.suite]
    if not cases:
        raise SystemExit("没有匹配的 case，请检查 --suite")

    settings = load_settings(PROJECT_ROOT / args.config)
    verify_off_settings = replace(
        settings,
        verify=VerifySettings(enable=False, max_rejections=settings.verify.max_rejections),
    )

    mock_proc = None
    if args.with_mock:
        mock_proc = _start_mock()
        print(f"[info] mock 服务就绪（端口 8000）")

    baseline_dir = PROJECT_ROOT / "eval" / "runs" / "baseline"
    baseline_dir.mkdir(parents=True, exist_ok=True)

    configs = [
        ("verify_on", settings),
        ("verify_off", verify_off_settings),
    ]

    results = {}
    try:
        for label, cfg in configs:
            print(f"[run] 配置 {label} ...")
            results[label] = {}
            for case in cases:
                runs_dir = baseline_dir / label
                results[label][case["name"]] = _run_config(
                    case, cfg, golden_dir, runs_dir, args.pass_k
                )
                print(f"  - {case['name']}: pass_rate={results[label][case['name']]['pass_rate']:.2f}")
    finally:
        if mock_proc is not None:
            _stop_mock(mock_proc)

    _print_comparison(results, cases)
    _write_outputs(results, cases, PROJECT_ROOT / args.out, PROJECT_ROOT / args.report)


def _print_comparison(results: dict, cases: list[dict]) -> None:
    print("\n================ 消融 baseline ================")
    for case in cases:
        name = case["name"]
        on = results["verify_on"][name]
        off = results["verify_off"][name]
        print(f"[{name}]")
        print(f"  verify_on : pass={on['pass_rate']:.2f} heal={on['heal_rate']:.2f} avg_rounds={on['avg_rounds']:.1f}")
        print(f"  verify_off: pass={off['pass_rate']:.2f} heal={off['heal_rate']:.2f} avg_rounds={off['avg_rounds']:.1f}")


def _write_outputs(results: dict, cases: list[dict], out_path: Path, report_path: Path) -> None:
    from datetime import datetime

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Agent 消融 baseline（评审 Agent 开/关）",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- 对比维度：`verify.enable`（语义评审 Agent）",
        "",
        "| case | 配置 | Pass@k | 自愈率 | 平均轮次 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        name = case["name"]
        for label in ("verify_on", "verify_off"):
            r = results[label][name]
            lines.append(
                f"| {name} | {label} | {r['pass_rate']:.2f} | {r['heal_rate']:.2f} | {r['avg_rounds']:.1f} |"
            )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n结果已写入：{out_path}")
    print(f"报告已写入：{report_path}")


if __name__ == "__main__":
    main()
