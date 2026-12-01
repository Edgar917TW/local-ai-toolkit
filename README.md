# local-ai-toolkit

Small, dependency-light command-line tools for running AI **entirely on your own PC** — written for Windows with a single consumer NVIDIA GPU, but nothing here is Windows-only.

[繁體中文說明](README.zh-TW.md)

| Tool | What it does | Needs |
|---|---|---|
| [`ollama/ollama_ask.py`](ollama/ollama_ask.py) | Ask a local Ollama model from the shell: text, images (vision models), long files, system prompts, output to file | Python 3.9+, [Ollama](https://ollama.com) |
| [`comfyui/zimage_gen.py`](comfyui/zimage_gen.py) | Batch text-to-image with Z-Image-Turbo through the ComfyUI API, one image per seed | Python 3.9+, a running [ComfyUI](https://github.com/comfyanonymous/ComfyUI) with the Z-Image-Turbo files |
| [`comfyui/ltx_i2v.py`](comfyui/ltx_i2v.py) | Image-to-video with an LTX-2.3 workflow **saved from the ComfyUI UI** — converts the UI workflow (subgraphs, reroutes) to API format on the fly | Python 3.9+, ComfyUI with LTX-2.3, your own saved workflow |
| [`comfyui/vidtools.py`](comfyui/vidtools.py) | Helpers for chaining AI video clips: last frame, sharpest frame, trim, concat, contact sheet | `av`, `numpy`, `pillow` (bundled with ComfyUI portable) |

`ollama_ask.py`, `zimage_gen.py` and `ltx_i2v.py` use only the Python standard library.

## Quick start

```powershell
git clone https://github.com/Edgar917TW/local-ai-toolkit
cd local-ai-toolkit

# Ollama
python ollama/ollama_ask.py --list
python ollama/ollama_ask.py "Summarize the plot of Hamlet in two sentences"
python ollama/ollama_ask.py -m qwen2.5vl -i photo.jpg "What text is in this image?"
python ollama/ollama_ask.py -f notes.txt -s "Summarize as bullet points" --ctx 16384 -o summary.txt

# ComfyUI (server running at http://127.0.0.1:8188)
python comfyui/zimage_gen.py examples/prompt.txt --seeds 1 2 3 --tag test
python comfyui/ltx_i2v.py out/test_s1.png "the camera slowly pushes in" --workflow my_ltx_i2v.json --sec 5 --tag clip1

# Video helpers (any Python with av/numpy/pillow, e.g. ComfyUI's python_embeded)
python comfyui/vidtools.py lastframe out/clip1.mp4 out/clip1_last.png
python comfyui/vidtools.py concat out/all.mp4 out/clip1.mp4 out/clip2.mp4
```

Run any script with `-h` for all options.

## Configuration

Everything is set with environment variables; nothing is hard-coded to a particular machine.

| Variable | Default | Used by |
|---|---|---|
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | `ollama_ask.py` |
| `OLLAMA_MODEL` | `qwen2.5:14b` | `ollama_ask.py` |
| `COMFY_HOST` | `http://127.0.0.1:8188` | ComfyUI scripts |
| `COMFY_OUT` | `./out` | where results are saved |
| `COMFY_DIR` | *(unset)* | optional: your ComfyUI folder; results are copied from `output/` instead of downloaded through the API |
| `LTX_WORKFLOW` | *(unset)* | default `--workflow` for `ltx_i2v.py` |

## Chaining video clips

LTX-2.3 clips are a few seconds long. To build a longer shot, chain them:

1. Render clip 1 from a start image.
2. Take its last frame (`vidtools.py lastframe`) — or, if the ending is blurry, the sharpest frame near the end (`vidtools.py sharpest`, then `trim` the clip to that frame).
3. Use that frame as the start image of clip 2. Repeat.
4. `vidtools.py concat` joins the clips and drops the duplicated first frame of each later clip.

`vidtools.py sheet` makes a contact sheet so you can check a clip without opening it.

## Notes for 16 GB GPUs

Ollama and ComfyUI share the same VRAM. Before a ComfyUI run, unload the LLM with `ollama stop <model>`; Ollama reloads it on the next request.

## `ltx_i2v.py` workflow requirements

ComfyUI's `/prompt` endpoint only takes API-format JSON, but the UI saves workflows with subgraphs and positional widget values. `ltx_i2v.py` flattens the **first subgraph** of a UI-saved workflow, so you can keep editing the graph in the UI. It expects:

- one subgraph node at the top level whose first input is the start `IMAGE` and whose output is a `VIDEO`;
- the subgraph node's widgets in this order: prompt, enhance-prompt (bool), width, height, seconds, fps, seed.

Run with `--dump` to print the converted workflow without queueing it. If your graph exposes its inputs in another order, edit `SUBGRAPH_WIDGETS` at the top of the script.

## License

[MIT](LICENSE). Model weights (Z-Image-Turbo, LTX-2.3, Qwen, …) are **not** included and have their own licenses.
