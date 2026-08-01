"""
run_eval.py — 跑分類器、收集預測結果(評測 Step 2)

對 sample-results/(或指定的 allure-results 資料夾)跑兩趟:
  1. rule-only  — 只有規則層,沒命中的一律「不確定」(等同 main.py --no-ai)
  2. full       — 規則層 + Gemini(等同 main.py 完整模式)

輸出 eval/predictions.csv,以 test_name 對齊 ground_truth.csv。

用法:
    python eval/run_eval.py                 # 預設讀 ../sample-results,跑 full(需 GEMINI_API_KEY)
    python eval/run_eval.py --no-ai         # 只跑規則層,full 欄位等同 rule-only(離線)
    python eval/run_eval.py --results-dir <路徑> --out <輸出.csv>
"""

import argparse
import csv
import sys
from pathlib import Path

# 讓 eval/ 底下能 import 到專案根目錄的模組
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from analyzer import load_failures, pre_classify  # noqa: E402
from classifier import classify_failures  # noqa: E402


def rule_only_predictions(failures: list[dict]) -> list[dict]:
    """規則層預測。命中→規則結果;沒命中→不確定/low(對齊 --no-ai)。"""
    out = []
    for f in failures:
        rule = pre_classify(f)
        if rule:
            out.append({"category": rule["category"], "confidence": rule["confidence"]})
        else:
            out.append({"category": "不確定", "confidence": "low"})
    return out


def full_predictions(failures: list[dict], use_ai: bool) -> list[dict]:
    """完整流程:規則層命中直接用,其餘送 Gemini(或 --no-ai 時標不確定)。"""
    out: list[dict | None] = [None] * len(failures)
    need_ai: list[tuple[int, dict]] = []
    for i, f in enumerate(failures):
        rule = pre_classify(f)
        if rule:
            out[i] = {"category": rule["category"], "confidence": rule["confidence"]}
        else:
            need_ai.append((i, f))

    if need_ai:
        if use_ai:
            ai_results = classify_failures([f for _, f in need_ai])
            for (i, _), r in zip(need_ai, ai_results):
                out[i] = {"category": r["category"], "confidence": r["confidence"]}
        else:
            for i, _ in need_ai:
                out[i] = {"category": "不確定", "confidence": "low"}

    return out  # type: ignore[return-value]


def main() -> int:
    parser = argparse.ArgumentParser(description="收集分類器預測結果(評測用)")
    parser.add_argument(
        "--results-dir",
        default=str(ROOT / "sample-results"),
        help="allure-results 資料夾(預設 sample-results/)",
    )
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "predictions.csv"),
        help="輸出 CSV 路徑(預設 eval/predictions.csv)",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="不呼叫 Gemini,full 欄位等同 rule-only(離線測試)",
    )
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")

    failures = load_failures(args.results_dir)
    print(f"[run_eval] 去重後失敗案例:{len(failures)} 筆")

    rule = rule_only_predictions(failures)
    n_hit = sum(1 for p in rule if p["category"] != "不確定")
    print(f"[run_eval] 規則層命中:{n_hit}/{len(failures)}")

    mode = "離線(--no-ai)" if args.no_ai else "full(規則 + Gemini)"
    print(f"[run_eval] 完整流程模式:{mode}")
    full = full_predictions(failures, use_ai=not args.no_ai)

    out_path = Path(args.out)
    with out_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "test_name",
            "predicted_label_rule_only",
            "predicted_conf_rule_only",
            "predicted_label_full",
            "predicted_conf_full",
        ])
        for f, r, fu in zip(failures, rule, full):
            writer.writerow([
                f["test_name"],
                r["category"], r["confidence"],
                fu["category"], fu["confidence"],
            ])

    print(f"[run_eval] 已寫入 {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
