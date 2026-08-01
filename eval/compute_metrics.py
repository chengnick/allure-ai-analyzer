"""
compute_metrics.py — 算指標並產出 results.md(評測 Step 3)

讀 eval/ground_truth.csv + eval/predictions.csv(以 test_name join),算:
  1. 整體準確率(rule-only vs full)——證明 LLM 有沒有加值
  2. 規則層覆蓋率 + 準確率——「明確案例零成本、高信心、零誤判」的直接證據
  3. Confidently-wrong 比例——被判「確定」卻答錯的比例(全工具最關鍵的安全指標)
  4. 「不確定」的精準度——標為不確定的案例中,真的模糊的比例

刻意不依賴 sklearn:指標全是計數,標準庫幾行就夠,專案維持 requests + dotenv 的精簡相依。

用法:
    python eval/compute_metrics.py            # 產出 eval/results.md 並印到終端
"""

import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
GT_PATH = HERE / "ground_truth.csv"
PRED_PATH = HERE / "predictions.csv"
OUT_PATH = HERE / "results.md"

LABELS = ["環境問題", "程式bug", "測試腳本問題", "不確定"]
UNCERTAIN = "不確定"


def _read_csv(path: Path) -> list[dict]:
    # predictions.csv 以 utf-8-sig 寫出(含 BOM),ground_truth.csv 為純 utf-8;
    # utf-8-sig 兩者都能正確讀取
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _join() -> list[dict]:
    gt = {r["test_name"]: r for r in _read_csv(GT_PATH)}
    preds = {r["test_name"]: r for r in _read_csv(PRED_PATH)}

    missing = set(gt) - set(preds)
    extra = set(preds) - set(gt)
    if missing:
        print(f"[warn] ground_truth 有但 predictions 缺:{sorted(missing)}")
    if extra:
        print(f"[warn] predictions 有但 ground_truth 缺:{sorted(extra)}")

    rows = []
    for name in gt:
        if name not in preds:
            continue
        rows.append({
            "test_name": name,
            "true": gt[name]["true_label"].strip(),
            "rule": preds[name]["predicted_label_rule_only"].strip(),
            "rule_conf": preds[name]["predicted_conf_rule_only"].strip(),
            "full": preds[name]["predicted_label_full"].strip(),
            "full_conf": preds[name]["predicted_conf_full"].strip(),
        })
    return rows


def accuracy(rows: list[dict], pred_key: str) -> tuple[int, int]:
    correct = sum(1 for r in rows if r[pred_key] == r["true"])
    return correct, len(rows)


def per_class(rows: list[dict], pred_key: str) -> dict[str, dict]:
    tp = defaultdict(int)
    fp = defaultdict(int)
    fn = defaultdict(int)
    support = defaultdict(int)
    for r in rows:
        support[r["true"]] += 1
        if r[pred_key] == r["true"]:
            tp[r[pred_key]] += 1
        else:
            fp[r[pred_key]] += 1
            fn[r["true"]] += 1

    out = {}
    for lbl in LABELS:
        if support[lbl] == 0 and tp[lbl] + fp[lbl] == 0:
            continue
        p = tp[lbl] / (tp[lbl] + fp[lbl]) if (tp[lbl] + fp[lbl]) else 0.0
        rec = tp[lbl] / (tp[lbl] + fn[lbl]) if (tp[lbl] + fn[lbl]) else 0.0
        f1 = 2 * p * rec / (p + rec) if (p + rec) else 0.0
        out[lbl] = {"precision": p, "recall": rec, "f1": f1, "support": support[lbl]}
    return out


def rule_coverage(rows: list[dict]) -> dict:
    """規則層:命中(非不確定)的覆蓋率與命中案例的準確率。"""
    hit = [r for r in rows if r["rule"] != UNCERTAIN]
    correct = sum(1 for r in hit if r["rule"] == r["true"])
    return {
        "n_total": len(rows),
        "n_hit": len(hit),
        "coverage": len(hit) / len(rows) if rows else 0.0,
        "accuracy": correct / len(hit) if hit else None,
        "n_correct": correct,
    }


def confidently_wrong(rows: list[dict], pred_key: str, conf_key: str) -> dict:
    """被判『確定』(confidence=high 且非不確定)卻答錯的比例。"""
    confident = [
        r for r in rows
        if r[conf_key] == "high" and r[pred_key] != UNCERTAIN
    ]
    wrong = sum(1 for r in confident if r[pred_key] != r["true"])
    return {
        "n_confident": len(confident),
        "n_wrong": wrong,
        "rate": wrong / len(confident) if confident else None,
    }


def uncertain_precision(rows: list[dict], pred_key: str) -> dict:
    """標為不確定的案例中,ground truth 也真的是不確定(模糊)的比例。"""
    flagged = [r for r in rows if r[pred_key] == UNCERTAIN]
    genuine = sum(1 for r in flagged if r["true"] == UNCERTAIN)
    return {
        "n_flagged": len(flagged),
        "n_genuine": genuine,
        "precision": genuine / len(flagged) if flagged else None,
    }


def _pct(x: float | None) -> str:
    return "N/A" if x is None else f"{x * 100:.1f}%"


def _ratio(n: int, d: int) -> str:
    return f"{n}/{d}"


def build_report(rows: list[dict]) -> str:
    n = len(rows)
    rule_acc = accuracy(rows, "rule")
    full_acc = accuracy(rows, "full")
    cov = rule_coverage(rows)
    cw_full = confidently_wrong(rows, "full", "full_conf")
    cw_rule = confidently_wrong(rows, "rule", "rule_conf")
    unc_full = uncertain_precision(rows, "full")

    # 偵測 full 是否其實沒跑到 Gemini(所有欄位與 rule-only 完全相同)
    full_equals_rule = all(r["full"] == r["rule"] and r["full_conf"] == r["rule_conf"] for r in rows)
    has_uncertain_gt = any(r["true"] == UNCERTAIN for r in rows)

    lines: list[str] = []
    lines.append("# Evaluation Results — Allure 失敗分類器")
    lines.append("")
    lines.append("> 本檔由 `python eval/compute_metrics.py` 自動產生;重跑即刷新。")
    lines.append(f"> 資料集:`eval/ground_truth.csv`({n} 筆去重後失敗案例,全部 `source=synthetic`)。")
    lines.append("")

    if full_equals_rule:
        lines.append("> ⚠️ **full 模式數字尚未產生**:`predictions.csv` 的 full 欄位與 rule-only 完全相同,")
        lines.append("> 表示本次收集預測時 Gemini 未實際被呼叫(例如網路/憑證阻擋或 `--no-ai`)。")
        lines.append("> 請在可連線 Gemini 的環境重跑 `python eval/run_eval.py` 後再跑本腳本,即可得到真正的 full 數字。")
        lines.append("> 下方 **規則層** 相關數字不受影響,為實測結果。")
        lines.append("")

    # 1. 整體準確率
    lines.append("## 1. 整體準確率(rule-only vs full)")
    lines.append("")
    lines.append("| 模式 | 準確率 | 正確數 |")
    lines.append("|---|---|---|")
    lines.append(f"| 規則層 only（`--no-ai`） | {_pct(rule_acc[0] / rule_acc[1])} | {_ratio(*rule_acc)} |")
    lines.append(f"| 完整（規則 + Gemini） | {_pct(full_acc[0] / full_acc[1])} | {_ratio(*full_acc)} |")
    lines.append("")
    delta = (full_acc[0] - rule_acc[0])
    if not full_equals_rule:
        lines.append(f"LLM 相對規則層的增量:**+{delta} 筆**（{_pct(rule_acc[0]/n)} → {_pct(full_acc[0]/n)}）。")
        lines.append("")

    # 2. 規則層覆蓋率與準確率
    lines.append("## 2. 規則層覆蓋率與準確率")
    lines.append("")
    lines.append("| 指標 | 數值 |")
    lines.append("|---|---|")
    lines.append(f"| 覆蓋率(規則命中占比) | {_pct(cov['coverage'])}({_ratio(cov['n_hit'], cov['n_total'])}) |")
    lines.append(f"| 命中案例準確率 | {_pct(cov['accuracy'])}（{_ratio(cov['n_correct'], cov['n_hit'])}） |")
    lines.append("")
    lines.append("規則層命中的案例**零成本、高信心**;這一格的準確率是「明確案例直接判、不浪費 token」主張的直接證據。")
    lines.append("")

    # 3. Confidently-wrong
    lines.append("## 3. Confidently-wrong 比例(最關鍵的安全指標)")
    lines.append("")
    lines.append("被分類器判為「確定」(confidence=high 且非不確定)卻與 ground truth 不符的比例。")
    lines.append("整個工具的設計哲學是「寧可說不知道,也不要自信答錯」,這個數字必須夠低。")
    lines.append("")
    lines.append("| 模式 | Confidently-wrong | 說明 |")
    lines.append("|---|---|---|")
    lines.append(f"| 規則層 only | {_pct(cw_rule['rate'])} | {_ratio(cw_rule['n_wrong'], cw_rule['n_confident'])}(高信心案例中答錯數) |")
    lines.append(f"| 完整 | {_pct(cw_full['rate'])} | {_ratio(cw_full['n_wrong'], cw_full['n_confident'])}(高信心案例中答錯數) |")
    lines.append("")

    # 4. 不確定精準度
    lines.append("## 4. 「不確定」的精準度")
    lines.append("")
    lines.append("被標為「不確定」的案例中,ground truth 也確實是模糊(`true_label=不確定`)的比例——")
    lines.append("用來檢查工具是不是拿「不確定」當偷懶的擋箭牌。")
    lines.append("")
    lines.append(f"- 完整模式標為不確定:**{unc_full['n_flagged']}** 筆")
    if not has_uncertain_gt:
        lines.append("- 本資料集所有案例的 ground truth 都有明確答案(無 `不確定` 標註),")
        lines.append("  因此此指標無對照基準,列為 **N/A**。若要讓此指標有意義,")
        lines.append("  需在 ground truth 中補入至少一筆「真的資訊不足」的模糊案例。")
    else:
        lines.append(f"- 其中真的模糊:{unc_full['n_genuine']} 筆 → 精準度 **{_pct(unc_full['precision'])}**")
    lines.append("")

    # 逐類 precision/recall/f1(full)
    lines.append("## 5. 逐類指標(完整模式)")
    lines.append("")
    lines.append("| 類別 | Precision | Recall | F1 | Support |")
    lines.append("|---|---|---|---|---|")
    pc = per_class(rows, "full")
    for lbl in LABELS:
        if lbl not in pc:
            continue
        m = pc[lbl]
        lines.append(f"| {lbl} | {_pct(m['precision'])} | {_pct(m['recall'])} | {m['f1']:.2f} | {m['support']} |")
    lines.append("")

    # 逐案明細
    lines.append("## 6. 逐案明細")
    lines.append("")
    lines.append("| test_name | 正解 | 規則層 | 完整 | 完整正確? |")
    lines.append("|---|---|---|---|---|")
    for r in sorted(rows, key=lambda x: x["test_name"]):
        ok = "✅" if r["full"] == r["true"] else "❌"
        lines.append(f"| `{r['test_name']}` | {r['true']} | {r['rule']} | {r['full']} | {ok} |")
    lines.append("")

    # 一句話總結
    lines.append("## 一句話總結")
    lines.append("")
    summary = (
        f"在 {n} 筆標註案例中,規則層覆蓋 {_pct(cov['coverage'])} 且"
        f"命中案例準確率 {_pct(cov['accuracy'])}"
        + ("(零誤判)" if cov["accuracy"] == 1.0 else "")
        + f";整體準確率 {_pct(full_acc[0]/full_acc[1])}"
        + (f",confidently-wrong 控制在 {_pct(cw_full['rate'])}" if cw_full["rate"] is not None else "")
        + "。"
    )
    lines.append(f"> {summary}")
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    rows = _join()
    report = build_report(rows)
    OUT_PATH.write_text(report, encoding="utf-8")
    print(report)
    print(f"\n[compute_metrics] 已寫入 {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
