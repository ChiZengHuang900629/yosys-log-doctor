# Yosys Log Doctor

貼上 Yosys 綜合日誌，找出第一個值得檢查的訊號或指令，取得繁體中文排查步驟與對應版本的官方文件。

**[開啟線上工具](https://chizenghuang900629.github.io/yosys-log-doctor/)**　·　[下載離線版](https://github.com/ChiZengHuang900629/yosys-log-doctor/archive/refs/heads/main.zip)　·　[在 Windows 執行](#start)

## 從一段日誌開始

在網頁選「訊號未驅動」，或將以下內容貼入輸入框，按 **分析日誌** 或 `Ctrl + Enter`。

```text
Yosys 0.40
Warning: Wire top.\lost is used but has no driver.
ERROR: Found 1 problems in 'check -assert'.
```

最後一行只說檢查失敗。第 2 行指出 `top.\lost` 已經被使用，卻找不到驅動來源。

| 排查結果 | 這個例子會看到什麼 |
| --- | --- |
| 關鍵日誌 | 第 2 行的 `Warning` 與第 3 行的檢查結果 |
| 診斷 | 訊號被使用，卻沒有驅動來源 |
| 下一步 | 找出使用端，核對賦值和子模組輸出，再執行 `proc`、`check -assert` |
| 文件 | [Yosys 0.40 · check](https://yosyshq.readthedocs.io/projects/yosys/en/0.40/cmd/check.html) |

## 這個工具能幫上什麼忙

- **定位錯誤。** 保留原始行號，讓你能回到日誌核對訊號、模組或指令。
- **核對版本。** 支援 Yosys 0.40 和 0.53 正式版。若兩份日誌混在一起，工具會提示你分開貼上。
- **安排排查順序。** 從接腳、參數到多重驅動與組合迴路，每項建議都附上下一步和官方文件。

分析自己的設計時，請貼上同一次執行的版本、失敗指令、第一個 `ERROR` 和附近的 `Warning`。可用 `yosys -V` 查版本。每次最多 20,000 字元。敏感日誌請使用本機副本。

<a id="start"></a>
## 在 Windows 執行

**瀏覽器版**　解壓縮後開啟 `index.html` 即可使用內建規則，無須安裝 Python。

**本機 AI 版**　使用 Windows x64、標準版 Python 3.13。在含有 `run.py` 的資料夾開啟 PowerShell，首次使用執行以下指令下載套件和模型，模型約 1.71 GB。

```powershell
py -3.13 run.py setup
py -3.13 run.py prepare
py -3.13 run.py ai
```

啟動後開啟 [本機頁面](http://127.0.0.1:8765)。之後只需執行最後一行。按 `Ctrl + C` 停止。若只需要本機規則 API，完成 `setup` 後執行 `py -3.13 run.py serve`。

<details>
<summary>在 PowerShell 取得排查結果</summary>

在服務執行期間，另開一個 PowerShell 視窗。

```powershell
$log = "Yosys 0.53`nWarning: Wire core.valid is used but has no driver."
$body = @{ log = $log } | ConvertTo-Json
$r = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/diagnose' -ContentType 'application/json' -Body $body
$r.lines
$r.answer | Select-Object title, steps, url
$r.reason
```

若 `answer` 為空，請依 `reason` 補上所需資訊。

</details>

[第三方軟體與授權說明](NOTICE.txt)
