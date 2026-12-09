from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from lang_agent.io.parser import Endpoint, parse_openapi


def _snake(name: str) -> str:
    """camelCase/PascalCase -> snake_case，如 listPets -> list_pets。"""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _operation_signatures(endpoint: Endpoint) -> list[str]:
    """生成用于在测试源码中匹配该操作的特征串。

    覆盖两层：
    1. `api_request(..., "METHOD", ..., "/path", ...)` 或 `context="METHOD /path"` 中的「方法+路径」；
    2. api 层函数名（operationId 转 snake_case，如 `create_pet`）。
    """
    method = endpoint.method.upper()
    path = endpoint.path
    snake = _snake(endpoint.operation_id)
    return [
        f'"{method} {path}"',
        snake,
    ]


def compute_generation_coverage(openapi_path: str | Path, testcases_dir: str | Path) -> dict:
    """计算生成测试对 OpenAPI 操作（method + path）的覆盖情况。

    判定「覆盖」的规则：某个操作的特征串（方法+路径 或 operation_id 的 snake_case）
    出现在任意 test_*.py 文件中。静态判定，不需要 mock 服务或 LLM。
    """
    endpoints = parse_openapi(openapi_path)
    testcases_dir = Path(testcases_dir)
    test_files = sorted(testcases_dir.glob("test_*.py")) if testcases_dir.exists() else []
    corpus = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in test_files)

    covered: list[Endpoint] = []
    missing: list[Endpoint] = []
    for ep in endpoints:
        if any(sig and sig in corpus for sig in _operation_signatures(ep)):
            covered.append(ep)
        else:
            missing.append(ep)

    total = len(endpoints)
    covered_count = len(covered)
    return {
        "openapi": str(openapi_path),
        "testcases_dir": str(testcases_dir),
        "test_files": len(test_files),
        "total_operations": total,
        "covered_operations": covered_count,
        "coverage": (covered_count / total) if total else 0.0,
        "covered": [{"method": e.method, "path": e.path, "operation_id": e.operation_id} for e in covered],
        "missing": [{"method": e.method, "path": e.path, "operation_id": e.operation_id} for e in missing],
    }


def _print_result(result: dict) -> None:
    total = result["total_operations"]
    covered = result["covered_operations"]
    rate = result["coverage"]
    print("========== 生成覆盖率 ==========")
    print(f"OpenAPI 操作总数：{total}")
    print(f"生成测试覆盖操作数：{covered}")
    print(f"覆盖率：{rate * 100:.1f}%")
    print("")
    print("已覆盖操作：")
    for op in result["covered"]:
        print(f"  - {op['method'].upper():<7} {op['path']:<20} {op['operation_id']}")
    if result["missing"]:
        print("未覆盖操作：")
        for op in result["missing"]:
            print(f"  - {op['method'].upper():<7} {op['path']:<20} {op['operation_id']}")
    else:
        print("未覆盖操作：无")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成测试对 OpenAPI 操作的覆盖量化")
    parser.add_argument("--openapi", default="data/petstore.yaml")
    parser.add_argument("--testcases", default="generated_tests/testcases")
    parser.add_argument("--out", default="eval/runs/generation_coverage.json")
    args = parser.parse_args()

    openapi_path = PROJECT_ROOT / args.openapi
    testcases_dir = PROJECT_ROOT / args.testcases
    result = compute_generation_coverage(openapi_path, testcases_dir)

    _print_result(result)

    out_path = PROJECT_ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n结果已写入：{out_path}")


if __name__ == "__main__":
    main()
