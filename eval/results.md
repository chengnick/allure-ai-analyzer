# Evaluation Results — Allure 失敗分類器

> 本檔由 `python eval/compute_metrics.py` 自動產生;重跑即刷新。
> 資料集:`eval/ground_truth.csv`(6 筆去重後失敗案例,全部 `source=synthetic`)。

> ⚠️ **full 模式數字尚未產生**:`predictions.csv` 的 full 欄位與 rule-only 完全相同,
> 表示本次收集預測時 Gemini 未實際被呼叫(例如網路/憑證阻擋或 `--no-ai`)。
> 請在可連線 Gemini 的環境重跑 `python eval/run_eval.py` 後再跑本腳本,即可得到真正的 full 數字。
> 下方 **規則層** 相關數字不受影響,為實測結果。

## 1. 整體準確率(rule-only vs full)

| 模式 | 準確率 | 正確數 |
|---|---|---|
| 規則層 only（`--no-ai`） | 33.3% | 2/6 |
| 完整（規則 + Gemini） | 33.3% | 2/6 |

## 2. 規則層覆蓋率與準確率

| 指標 | 數值 |
|---|---|
| 覆蓋率(規則命中占比) | 33.3%(2/6) |
| 命中案例準確率 | 100.0%（2/2） |

規則層命中的案例**零成本、高信心**;這一格的準確率是「明確案例直接判、不浪費 token」主張的直接證據。

## 3. Confidently-wrong 比例(最關鍵的安全指標)

被分類器判為「確定」(confidence=high 且非不確定)卻與 ground truth 不符的比例。
整個工具的設計哲學是「寧可說不知道,也不要自信答錯」,這個數字必須夠低。

| 模式 | Confidently-wrong | 說明 |
|---|---|---|
| 規則層 only | 0.0% | 0/2(高信心案例中答錯數) |
| 完整 | 0.0% | 0/2(高信心案例中答錯數) |

## 4. 「不確定」的精準度

被標為「不確定」的案例中,ground truth 也確實是模糊(`true_label=不確定`)的比例——
用來檢查工具是不是拿「不確定」當偷懶的擋箭牌。

- 完整模式標為不確定:**4** 筆
- 本資料集所有案例的 ground truth 都有明確答案(無 `不確定` 標註),
  因此此指標無對照基準,列為 **N/A**。若要讓此指標有意義,
  需在 ground truth 中補入至少一筆「真的資訊不足」的模糊案例。

## 5. 逐類指標(完整模式)

| 類別 | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| 環境問題 | 100.0% | 100.0% | 1.00 | 2 |
| 程式bug | 0.0% | 0.0% | 0.00 | 2 |
| 測試腳本問題 | 0.0% | 0.0% | 0.00 | 2 |
| 不確定 | 0.0% | 0.0% | 0.00 | 0 |

## 6. 逐案明細

| test_name | 正解 | 規則層 | 完整 | 完整正確? |
|---|---|---|---|---|
| `test_admin_api[alpha-POST-summaryReport]` | 程式bug | 不確定 | 不確定 | ❌ |
| `test_admin_api[gamma-POST-userList]` | 測試腳本問題 | 不確定 | 不確定 | ❌ |
| `test_api[gamma-POST-getItemList]` | 程式bug | 不確定 | 不確定 | ❌ |
| `test_login[alpha-user]` | 環境問題 | 環境問題 | 環境問題 | ✅ |
| `test_login[beta-admin]` | 環境問題 | 環境問題 | 環境問題 | ✅ |
| `test_user_api[beta-POST-getBalance]` | 測試腳本問題 | 不確定 | 不確定 | ❌ |

## 一句話總結

> 在 6 筆標註案例中,規則層覆蓋 33.3% 且命中案例準確率 100.0%(零誤判);整體準確率 33.3%,confidently-wrong 控制在 0.0%。
