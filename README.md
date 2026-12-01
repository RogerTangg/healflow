<div align="center">

# HealFlow

**透過蒸餾無障礙樹（AXTree）實現的自我修復瀏覽器自動化**
Self-healing browser automation via a distilled accessibility tree

[![CI](https://github.com/RogerTangg/healflow/actions/workflows/ci.yml/badge.svg)](https://github.com/RogerTangg/healflow/actions/workflows/ci.yml)

繁體中文 · [English](README.en.md)

</div>

![HealFlow 儀表板：V3 改版後，Claude 選中「Recipient name」欄位並修復該步驟](docs/images/dashboard.png)

網站一改版，Playwright／Selenium 腳本裡寫死的 selector 就會失效；改用 LLM 驅動的瀏覽器 agent 雖然不怕改版，卻每執行一次都要付一次 token 費用與推論延遲。

HealFlow 結合兩者：**平時以零 LLM 成本重播 selector（Fast Path）；selector 失效時，才把頁面蒸餾成精簡的無障礙樹交給 Claude 定位元素（Healing Path），並自動寫回新的穩定 selector（Auto-Patch）**，讓下一次執行回到 Fast Path。

## 實驗結果摘要

10 個標準任務 × 靶場三個版本（V1 基準版／V2 DOM 重構／V3 UI 改版），每組重複 5 次。

| | 傳統 Playwright | HealFlow 首次遇到改版 | Auto-Patch 之後 |
|---|---|---|---|
| V2／V3 任務成功率 | **0%** | **100%** | **100%** |
| 10 個任務總耗時 | 約 22 秒（第一步即失敗） | 約 230 秒 | **10.8 秒** |
| Claude 費用（Opus 5.5） | — | $0.316 | **$0** |

- **Context 壓縮**：Distilled AXTree 比 Raw HTML 少 81–92%（靶場）、96%（GitHub）、92%（Wikipedia）。
- **對照純 LLM agent**：改版後重複執行 50 次，純 LLM agent（Opus 5.5）累積花費 **$15.66**，HealFlow 為 **$0.32**。
- **小模型也夠用**：以 Haiku 5.5 修復，成功率同樣 100%，每次修復的費用約為 Opus 的 1/36。

完整數據與方法見〈[量化實驗](#量化實驗)〉。

## 運作方式

![單一步驟的雙軌執行流程](docs/images/dual-track.svg)

1. **Fast Path（快速路徑）**：以 Playwright 重播已存的 selector（2 秒逾時），並驗證該步驟的**後置條件**（例如「購物車裡真的有這個商品」）。成功就完成這一步，不呼叫 LLM。
2. **Healing Path（修復路徑）**：透過 Chrome DevTools Protocol 擷取無障礙樹並修剪，每個可互動元素編上 `[ref_id]`。Claude 以 **Structured Outputs** 回傳 `ref_id`，JSON Schema 將它限制在頁面上實際存在的元素，因此不會產生不存在的 selector。動作完成後再次驗證後置條件；若選錯，會帶著失敗原因讓 Claude 重選。
3. **Auto-Patch（自動補丁）**：在動作**之前**為選中的元素產生穩定 selector（`data-testid` > 唯一 `id` > `aria-label` > 語意屬性 > 結構路徑），修復成功後寫回 SQLite，下次執行即回到 Fast Path。

蒸餾後交給 Claude 的頁面長這樣（靶場 V2：所有 id 與 class 都被雜湊、按鈕外多包三層 `div`）：

```text
page "HealFlow Sandbox Shop"
  main
    search
      [7] textbox "Search products..." (value="")
      [8] button "Search"
      [9] combobox "Category" (value="All", options=All | Keyboards | Audio | Displays | Accessories)
    article
      heading "Wireless Mechanical Keyboard"
      text "Keyboards · $120"
      [11] button "Add to Cart"
```

## 系統架構

![HealFlow 系統架構](docs/images/architecture.svg)

| 子系統 | 技術 | 說明 |
|---|---|---|
| `backend/` | Python 3.12、FastAPI、Playwright（async）、CDP、SQLAlchemy（async SQLite）、Pydantic v2、Anthropic SDK | 雙軌執行引擎、AXTree 蒸餾、Claude 修復器、REST 與 WebSocket API |
| `frontend/` | Next.js 16（App Router）、TypeScript、Tailwind CSS 4、shadcn/ui | 即時瀏覽器畫面與修復框、步驟時間軸、遙測、執行紀錄；繁中／英文介面 |
| `sandbox-site/` | Vite、React | 可控的電商靶場，`?version=v1\|v2\|v3` 一鍵切換三種改版 |
| `backend/benchmarks/` | matplotlib | 三組量化實驗、摘要 CSV 與圖表 |

## 快速開始

### Docker（一鍵啟動）

```bash
cp backend/.env.example backend/.env   # 填入 ANTHROPIC_API_KEY（只有自我修復需要）
docker compose up --build
```

開啟 <http://localhost:3000> 儀表板：選擇工作流與網站版本，按「執行」。API 在 `:8000`，靶場在 `:5180`。
連接埠可調整，例如 `FRONTEND_PORT=3100 BACKEND_PORT=8001 docker compose up --build`。

### 本地開發

需要 Python 3.12＋[uv](https://docs.astral.sh/uv/)、Node.js 22＋pnpm。

```bash
make install        # 安裝三個子專案的依賴與 Chromium
make dev-sandbox    # 靶場        http://localhost:5180
make dev-backend    # API         http://localhost:8000
make dev-frontend   # 儀表板      http://localhost:3000
make test           # 後端測試
make lint
```

### 設定

`backend/.env`（範本見 [`backend/.env.example`](backend/.env.example)）：

| 變數 | 預設值 | 說明 |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Healing Path 需要；Fast Path 不需要 |
| `HEALFLOW_HEALER_MODEL` | `claude-opus-5-5` | 例如改為 `claude-haiku-5-5` |
| `HEALFLOW_HEALER_EFFORT` | `low` | 從清單中選一個元素屬於簡單任務 |
| `HEALFLOW_FAST_PATH_TIMEOUT_MS` | `2000` | Fast Path 逾時 |
| `HEALFLOW_HEAL_MAX_ATTEMPTS` | `2` | 選錯時的重試次數 |
| `HEALFLOW_HEAL_HIGHLIGHT_PAUSE_MS` | `0` | 錄製 Demo 時讓修復框停留；做實驗時保持 0 |

## 量化實驗

每次執行使用全新的瀏覽器 context；任務是否成功一律以靶場的 `window.__sandbox` 真實狀態判定（例如訂單裡的姓名、Email、地址是否填在正確欄位），而不只是「沒有拋出例外」。

### Experiment 1：Context 壓縮

![Context 大小比較](backend/benchmarks/results/charts/exp1_compression.png)

| 頁面 | Raw HTML | Cleaned DOM | Distilled AXTree | 減少 |
|---|---:|---:|---:|---:|
| 靶場（4 頁 × 3 版本） | 1,303–3,784 | 212–1,343 | 128–526 | 81–92% |
| GitHub 專案頁 | 182,053 | 26,759 | 7,692 | 95.8% |
| Wikipedia 條目 | 217,632 | 77,042 | 18,394 | 91.5% |
| Hacker News 首頁 | 11,016 | 8,113 | 4,509 | 59.1% |

Token 以 tiktoken `o200k_base` 計算；Claude 的實際用量以 API 回傳為準。Cleaned DOM 為常見的 HTML 清理基準（移除 script／style／svg，屬性只保留語意白名單）。

### Experiment 2：改版存活率與 Auto-Patch 效益

![任務成功率](backend/benchmarks/results/charts/exp2_success_rate.png)
![總耗時](backend/benchmarks/results/charts/exp2_latency.png)

### Experiment 3：成本與延遲

純 LLM agent：每一步都由 Claude 在 AXTree 上定位，不重播 selector。

![累積成本與耗時](backend/benchmarks/results/charts/exp3_cumulative.png)

| 方式（10 個任務合計） | 費用 | 耗時 | 成功率 |
|---|---:|---:|---:|
| 純 LLM agent（Opus 5.5） | $0.31 | 122–128 秒 | 100% |
| 純 LLM agent（Haiku 5.5） | $0.009 | 106–107 秒 | 100% |
| HealFlow，改版後首次（Opus 5.5） | $0.316 | 226–235 秒 | 100% |
| HealFlow，改版後首次（Haiku 5.5） | $0.009 | 210–212 秒 | 100% |
| HealFlow，Auto-Patch 之後 | **$0** | **10.8 秒** | 100% |

原始數據：[`exp1_compression.csv`](backend/benchmarks/results/summary/exp1_compression.csv)、[`exp2_exp3_suites.csv`](backend/benchmarks/results/summary/exp2_exp3_suites.csv)。重現方式：

```bash
make bench-exp1          # 免費
make bench-exp2          # 可中斷續跑，內建花費上限
make bench-exp2-haiku
make bench-exp3
make bench-charts        # 重新產生摘要與圖表（中文與英文版）
```

### 限制

- 靶場與任務由本專案設計，改版受控，因此 100% 成功率證明的是機制可行，而非在任意真實網站上的穩健度；在真實網站上驗證是下一步。
- HealFlow 首次修復比純 LLM agent 慢，因為每一步會先等 Fast Path 逾時（2 秒）；這段時間只在改版後付一次，縮短逾時即可降低。
- 靶場首頁的 HTML 本身很精簡，壓縮率（約 81%）低於臃腫的真實網站。
- 每次修復的費用依 2026 年 12 月的公開價格估算。

## 專案結構

```text
healflow/
├── backend/
│   ├── app/
│   │   ├── api/          # REST、WebSocket、RunHub 事件匯流排
│   │   ├── engine/       # axtree.py · executor.py · healer.py · selector.py · browser.py
│   │   ├── models/       # SQLAlchemy 資料表、Pydantic schema、事件
│   │   └── services/     # 執行服務（瀏覽器、串流、寫回）
│   ├── benchmarks/       # 10 個任務、三組實驗、圖表
│   └── tests/            # pytest（含真實擷取的 golden 測試）
├── frontend/             # Next.js 儀表板
├── sandbox-site/         # Vite 靶場（V1／V2／V3）
├── docs/images/          # README 圖片
└── compose.yaml          # docker compose 一鍵啟動
```
