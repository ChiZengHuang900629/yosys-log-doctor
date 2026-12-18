# Yosys Log Doctor ｜ 地端 EDA 錯誤排查助手

**[開啟互動展示](https://chizenghuang900629.github.io/yosys-log-doctor/) · [看實驗與論文對照](EXPERIMENTS.md) · [查 120 筆逐題結果](results.json)**

貼上一次 Yosys 綜合日誌，找出值得先看的警告、對應版本的官方說明，以及三個中文排查步驟。支援 Windows x64、CPU 與 Yosys 0.40 / 0.53 正式版。

Offline Yosys log triage on Windows. A multilingual embedding model retrieves versioned help entries. A local 1.5B model chooses evidence or abstains. A constrained renderer returns traceable troubleshooting steps in Traditional Chinese.

## 30 秒看懂

打開展示頁，點「訊號未驅動」，或貼上以下內容後按「分析日誌」。

```text
Yosys 0.40
Warning: Wire top.\lost is used but has no driver.
ERROR: Found 1 problems in 'check -assert'.
```

最後一行只告訴你檢查失敗。**第 2 行**才指出是哪條線。工具會定位到 `check`，引導你追蹤 `lost` 的賦值與輸出接線，修正後重跑 `check -assert`，並連到 [0.40 的 check 文件](https://yosyshq.readthedocs.io/projects/yosys/en/0.40/cmd/check.html)。

再試「版本衝突」。混入兩次執行時，工具會先請你拆開日誌，避免把另一版的指令套進目前的流程。

## 主要貢獻

- **同一條命令，用兩版工具實跑。** 0.40 拒絕 `check -force-detailed-loop-check`，0.53 接受。可用一個命令重建 14 組 Verilog / 命令案例與對照組。
- **追溯每個判斷。** 從日誌擷取版本和錯誤行，使用 Qwen3-Embedding、BM25 與 RRF 排序。Qwen2.5 只能選三筆來源之一或保留回答。中文步驟由經整理的診斷條目提供，來源網址由程式固定。
- **分開衡量找資料與做判斷。** 40 題依問題分組，10 題開發、30 題測試。公開各題的候選、選擇與耗時，並附純規則對照。
- **可離線操作。** 公開展示使用瀏覽器規則比對。完整模型只在使用者自行啟動的本機服務執行。沒有付費推論 API，也不執行貼入的命令。

<a id="results"></a>
## 實測結果

**23 題可回答案例中，純向量版答對 13 題，完整流程答對 23 題。** 進步幅度最大的是加入關鍵字，從 13 題增加到 22 題。版本篩選補上 1 題。最後的證據檢查避免將一次成功執行誤報成錯誤。

| CPU 設定 | 來源 Hit@3 | 診斷與版本皆正確 | 錯版本建議 ↓ | 回答覆蓋 | 正確保留回答 | P50 / P95 秒 |
|---|---:|---:|---:|---:|---:|---:|
| 純向量 | 15/23 | 13/23 | 1/23 | 22/23 | 0/7 | 1.87 / 8.44 |
| 向量＋BM25＋RRF | 22/23 | 22/23 | 0/23 | 23/23 | 1/7 | 1.75 / 7.84 |
| 再篩選版本 | 23/23 | 23/23 | 0/23 | 23/23 | 6/7 | 1.74 / 7.98 |
| 再解析日誌與核對證據 | **23/23** | **23/23** | **0/23** | **23/23** | **7/7** | **0.99 / 2.64** |

Windows 筆電，Ryzen 9 7945HX，6 個 CPU 執行緒。兩個模型與 Python 合計的工作集取樣峰值約 **3.19 GiB**。P50 涵蓋 30 題，完整流程只計可回答題為 **1.77 秒**。測試集由專案作者建立，與診斷規則共用錯誤類型，純規則模式也能通過這 30 題。這組結果支持混合檢索與版本檢查的效用，尚無法證明 LLM 在陌生日誌上優於規則。

**值得重看的失敗案例**　`test-05` 是 0.40 的多重驅動錯誤。純向量版選到 0.53 的選項說明。完整流程把 `0.40/drivers` 排在第一，選回相符的警告與排查步驟。[候選明細與限制](EXPERIMENTS.md)

<a id="start"></a>
## 在 Windows 上執行

| 想試的功能 | 需要的環境 |
|---|---|
| 瀏覽器展示 | 開啟上方連結，或解壓完整專案後雙擊 `index.html` |
| 本機規則 API | 標準版 CPython 3.13 x64，執行 `setup` 再執行 `serve` |
| 本機 AI 或一鍵評測 | 同上，再執行 `prepare`。兩個模型約 1.71 GB，另需工具與虛擬環境空間 |
| 重建日誌、跑完整測試 | 另裝 Node.js 22，實測 22.17.0。直接使用內建 WASI，無 npm 依賴 |

**首次安裝**　可從 [GitHub ZIP](https://github.com/ChiZengHuang900629/yosys-log-doctor/archive/refs/heads/main.zip) 解壓後，在含有 `run.py` 的資料夾開啟 PowerShell。也可使用 Git。

```powershell
git clone https://github.com/ChiZengHuang900629/yosys-log-doctor.git
Set-Location yosys-log-doctor
py -3.13 run.py setup
py -3.13 run.py prepare
```

`setup` 建立 `.local\venv`，依 SHA-256 清單安裝套件。`prepare` 下載並驗證 CPU 執行檔、模型及兩版 YoWASP 套件。初次安裝需要連網，完成後可以斷網。若來源檔雜湊改變，請查證上游版本，保留完整性檢查。

**啟動完整 AI 版**

```powershell
py -3.13 run.py ai
```

看到啟動完成後，開啟 [http://127.0.0.1:8765](http://127.0.0.1:8765)。頁面右上顯示「本機 Qwen · CPU」。用 Ctrl+C 停止。只需要規則版時，可改用 `py -3.13 run.py serve`。

**重現與測試**　先關閉已啟動的服務，讓測試能使用同一個連接埠。

```powershell
py -3.13 run.py test
py -3.13 run.py replay
py -3.13 run.py evaluate
```

最後一行會跑 30 題 × 4 種設定，完成後更新本機 `results.json`。意外中斷可執行 `py -3.13 run.py evaluate --resume`。續跑只讀取程式與資料指紋一致的紀錄。使用全新執行比較耗時與記憶體。

## API 範例

在另一個 PowerShell 視窗貼上以下命令。

```powershell
$log = "Yosys 0.53`nWarning: Wire core.valid is used but has no driver."
$body = @{ log = $log } | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/diagnose' -ContentType 'application/json' -Body $body
$result.lines
$result.answer | Select-Object title, steps, url
$result.reason
```

`GET /health` 顯示執行模式。`POST /api/diagnose` 僅接受單一 `log` 字串，最多 20,000 字元。`answer` 為空時查看 `reason`，`retrieved` 保留候選 ID。錯誤輸入回覆 4xx，服務忙碌回覆 429。

## 資料與使用邊界

- 公開頁使用內建規則和版本化說明，禁止網頁腳本發出連線請求。頁面載入及主動點選外部文件仍會連到對應網站。處理機密設計前，請使用經審閱的本機副本，依組織規範去識別化。
- API 僅綁定本機，限制 Host、Origin、請求長度與同時推論數，關閉存取日誌。推論程序採用臨時憑證。本機其他程式仍能使用診斷 API，請勿對外轉發連接埠。
- 支援 14 類常見診斷。版本缺失、開發版、矛盾或未辨識格式可能保留回答。混合多次建置及複雜巨集可能造成誤判。診斷步驟需要工程師依規格驗證。
- [診斷條目](catalog.js) · [版本與檢索](engine.py) · [模型設定](models.py) · [RTL 案例](replay.py) · [題庫](cases.json) · [第三方聲明](NOTICE.txt)
