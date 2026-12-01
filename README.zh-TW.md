# local-ai-toolkit

一組輕量的命令列工具，讓 AI **完全在自己的電腦上**執行。以 Windows ＋ 單張 NVIDIA 消費級顯示卡為主要環境，但沒有綁定 Windows。

[English](README.md)

| 工具 | 功能 | 需要 |
|---|---|---|
| [`ollama/ollama_ask.py`](ollama/ollama_ask.py) | 在命令列問本機 Ollama 模型：文字、圖片（視覺模型）、長文件、系統提示、輸出到檔案 | Python 3.9+、[Ollama](https://ollama.com) |
| [`comfyui/zimage_gen.py`](comfyui/zimage_gen.py) | 透過 ComfyUI API 用 Z-Image-Turbo 批次文生圖，每個 seed 一張 | Python 3.9+、執行中的 [ComfyUI](https://github.com/comfyanonymous/ComfyUI) 和 Z-Image-Turbo 模型 |
| [`comfyui/ltx_i2v.py`](comfyui/ltx_i2v.py) | 用你**在 ComfyUI 介面存的** LTX-2.3 工作流程做圖生影片，自動把介面格式（含子圖、Reroute）轉成 API 格式 | Python 3.9+、裝好 LTX-2.3 的 ComfyUI、你自己的工作流程檔 |
| [`comfyui/vidtools.py`](comfyui/vidtools.py) | 串接 AI 影片片段用的小工具：最後一格、最清晰一格、剪輯、串接、縮圖總覽 | `av`、`numpy`、`pillow`（ComfyUI 可攜版已內建） |

`ollama_ask.py`、`zimage_gen.py`、`ltx_i2v.py` 只用 Python 標準函式庫。

## 快速開始

```powershell
git clone https://github.com/Edgar917TW/local-ai-toolkit
cd local-ai-toolkit

# Ollama
python ollama/ollama_ask.py --list
python ollama/ollama_ask.py "用一句話介紹台北"
python ollama/ollama_ask.py -m qwen2.5vl -i photo.jpg "圖裡寫了什麼字？"
python ollama/ollama_ask.py -f notes.txt -s "整理成條列重點" --ctx 16384 -o summary.txt

# ComfyUI（伺服器在 http://127.0.0.1:8188）
python comfyui/zimage_gen.py examples/prompt.txt --seeds 1 2 3 --tag test
python comfyui/ltx_i2v.py out/test_s1.png "鏡頭緩緩推近" --workflow my_ltx_i2v.json --sec 5 --tag clip1

# 影片工具（任何裝了 av/numpy/pillow 的 Python，例如 ComfyUI 的 python_embeded）
python comfyui/vidtools.py lastframe out/clip1.mp4 out/clip1_last.png
python comfyui/vidtools.py concat out/all.mp4 out/clip1.mp4 out/clip2.mp4
```

每支腳本加 `-h` 可以看全部參數。

## 設定

全部用環境變數設定，沒有寫死任何電腦的路徑。

| 變數 | 預設值 | 用途 |
|---|---|---|
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | `ollama_ask.py` |
| `OLLAMA_MODEL` | `qwen2.5:14b` | `ollama_ask.py` |
| `COMFY_HOST` | `http://127.0.0.1:8188` | ComfyUI 腳本 |
| `COMFY_OUT` | `./out` | 結果存放位置 |
| `COMFY_DIR` | （不設） | 選用：你的 ComfyUI 資料夾；設定後直接從 `output/` 複製結果，不經 API 下載 |
| `LTX_WORKFLOW` | （不設） | `ltx_i2v.py` 預設的 `--workflow` |

## 串接影片片段

LTX-2.3 每段只有幾秒。要做長一點的鏡頭可以接力：

1. 用起始圖做第 1 段。
2. 取最後一格（`vidtools.py lastframe`）；如果結尾模糊，改取結尾附近最清晰的一格（`vidtools.py sharpest`），再用 `trim` 把影片剪到那一格。
3. 用那張圖當第 2 段的起始圖，依此類推。
4. 用 `vidtools.py concat` 接起來，它會自動去掉後面每段重複的第一格。

`vidtools.py sheet` 可以產生縮圖總覽，不用打開影片也能快速檢查。

## 16 GB 顯示卡的注意事項

Ollama 和 ComfyUI 共用顯示記憶體。跑 ComfyUI 前先用 `ollama stop <模型>` 釋放；下次問 Ollama 時它會自動重新載入。

## `ltx_i2v.py` 對工作流程的要求

ComfyUI 的 `/prompt` 只接受 API 格式，但介面存的檔案含子圖和依位置排列的參數。`ltx_i2v.py` 會把介面工作流程的**第一個子圖**攤平，所以你可以繼續在介面裡改圖。需要：

- 最上層有一個子圖節點，第一個輸入是起始 `IMAGE`，輸出是 `VIDEO`；
- 子圖節點的參數依序為：提示詞、是否改寫提示詞（布林）、寬、高、秒數、fps、seed。

加 `--dump` 只印出轉換結果、不送出執行。如果你的子圖參數順序不同，改腳本開頭的 `SUBGRAPH_WIDGETS`。

## 授權

[MIT](LICENSE)。模型權重（Z-Image-Turbo、LTX-2.3、Qwen 等）**不包含**在內，各有自己的授權條款。
