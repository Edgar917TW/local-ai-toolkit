"""Image-to-video with an LTX-2.3 workflow saved from the ComfyUI UI.

  python ltx_i2v.py start.png "prompt or prompt.txt" --workflow my_ltx_i2v.json --sec 5 --seed 1 --tag clip1

ComfyUI's API only accepts "API format" workflows, while the UI saves workflows
with subgraphs, reroutes and positional widget values. This script converts a
UI-saved workflow to API format on the fly, so you can keep editing the
workflow in the UI and still drive it from the command line.

What the workflow must look like (check with --dump first):
  * the top level holds one subgraph node, plus LoadImage / SaveVideo nodes
  * the subgraph's first input is the start IMAGE and its output is a VIDEO
  * the subgraph node's widgets are, in order:
      prompt, enhance prompt (bool), width, height, seconds, fps, seed
If your workflow exposes its inputs in another order, adjust SUBGRAPH_WIDGETS.

The workflow path can also come from the LTX_WORKFLOW environment variable.
"""
import argparse
import json
import os
import time
from pathlib import Path

import comfy_api

FRONTEND_ONLY = {"Reroute", "MarkdownNote", "Note"}
SUBGRAPH_INPUT, SUBGRAPH_OUTPUT = -10, -20
SUBGRAPH_WIDGETS = ["prompt", "enhance", "w", "h", "sec", "fps", "seed"]


def widget_names(info):
    """Widget input names in the order the UI stores widgets_values."""
    names = []
    for section in ("required", "optional"):
        for name, spec in info["input"].get(section, {}).items():
            typ = spec[0]
            opts = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
            if opts.get("forceInput"):
                continue
            if isinstance(typ, list) or typ in ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"):
                names.append(name)
                if typ == "INT" and (opts.get("control_after_generate") or name in ("seed", "noise_seed")):
                    names.append(None)  # the UI stores a control_after_generate slot here
    return names


def build(wf, sub_values, image_name, save_prefix):
    """Flatten the workflow's first subgraph into an API-format prompt."""
    sg = wf["definitions"]["subgraphs"][0]
    nodes = {n["id"]: n for n in sg["nodes"]}
    links = {l["id"]: l for l in sg["links"]}
    info = {}

    def resolve(origin_id, origin_slot):
        """Follow reroutes; return ('link', [id, slot]) or ('value', v) for subgraph inputs."""
        while origin_id in nodes and nodes[origin_id]["type"] == "Reroute":
            l = links[nodes[origin_id]["inputs"][0]["link"]]
            origin_id, origin_slot = l["origin_id"], l["origin_slot"]
        if origin_id == SUBGRAPH_INPUT:
            return "value", sub_values[origin_slot]
        return "link", [str(origin_id), origin_slot]

    api = {}
    for nid, n in nodes.items():
        if n["type"] in FRONTEND_ONLY:
            continue
        if n["type"] not in info:
            info[n["type"]] = comfy_api.request(f"/object_info/{n['type']}")[n["type"]]
        node_info = info[n["type"]]
        inputs = {}
        wvals = n.get("widgets_values") or []
        if isinstance(wvals, dict):
            inputs.update(wvals)
        else:
            names = widget_names(node_info)
            ui_names = [i["widget"]["name"] for i in n.get("inputs", []) if i.get("widget")]
            if ui_names:
                spec = {**node_info["input"].get("required", {}), **node_info["input"].get("optional", {})}
                names_ui = []
                for nm in ui_names:
                    names_ui.append(nm)
                    s = spec.get(nm, [None])
                    o = s[1] if len(s) > 1 and isinstance(s[1], dict) else {}
                    if s[0] == "INT" and (o.get("control_after_generate") or nm in ("seed", "noise_seed")):
                        names_ui.append(None)
                # widgets not exposed as inputs keep object_info order after the listed ones
                names = names_ui + [x for x in names if x and x not in names_ui]
            for name, value in zip(names, wvals):
                if name is not None:
                    inputs[name] = value
        for inp in n.get("inputs", []):
            if inp.get("link") is None:
                continue
            l = links[inp["link"]]
            _, val = resolve(l["origin_id"], l["origin_slot"])
            inputs[inp["name"]] = val
        api[str(nid)] = {"class_type": n["type"], "inputs": inputs}

    # The subgraph's image input and video output live outside it: wire our own nodes.
    for nid, n in nodes.items():
        for inp in n.get("inputs", []):
            l = links.get(inp.get("link"))
            if l and l["origin_id"] == SUBGRAPH_INPUT and l["origin_slot"] == 0:
                api[str(nid)]["inputs"][inp["name"]] = ["9001", 0]
    api["9001"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    out_link = next(l for l in sg["links"] if l["target_id"] == SUBGRAPH_OUTPUT)
    api["9002"] = {"class_type": "SaveVideo", "inputs": {
        "video": [str(out_link["origin_id"]), out_link["origin_slot"]],
        "filename_prefix": save_prefix, "format": "auto", "codec": "auto"}}
    return api


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image", help="start frame")
    p.add_argument("prompt", help="prompt text, or a path to a UTF-8 text file")
    p.add_argument("--workflow", default=os.environ.get("LTX_WORKFLOW"),
                   help="UI-saved workflow .json (or set LTX_WORKFLOW)")
    p.add_argument("--w", type=int, default=1280)
    p.add_argument("--h", type=int, default=720)
    p.add_argument("--sec", type=int, default=5)
    p.add_argument("--fps", type=int, default=25)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--enhance", action="store_true", help="let the workflow's prompt enhancer rewrite the prompt")
    p.add_argument("--tag", default="clip", help="output name")
    p.add_argument("--dump", action="store_true", help="print the API-format workflow and exit")
    a = p.parse_args()
    if not a.workflow:
        p.error("pass --workflow or set LTX_WORKFLOW")

    prompt = Path(a.prompt).read_text(encoding="utf-8").strip() if Path(a.prompt).is_file() else a.prompt
    wf = json.loads(Path(a.workflow).read_text(encoding="utf-8"))
    inst = next(n for n in wf["nodes"] if n["type"] == wf["definitions"]["subgraphs"][0]["id"])
    vals = [None] + list(inst["widgets_values"])  # slot 0 is the image
    ours = {"prompt": prompt, "enhance": a.enhance, "w": a.w, "h": a.h, "sec": a.sec, "fps": a.fps, "seed": a.seed}
    for i, key in enumerate(SUBGRAPH_WIDGETS, start=1):
        vals[i] = ours[key]

    image_name = Path(a.image).name if a.dump else comfy_api.upload_image(a.image)
    api = build(wf, vals, image_name, f"toolkit/{a.tag}")
    if a.dump:
        print(json.dumps(api, ensure_ascii=False, indent=1))
        return

    t0 = time.time()
    entry = comfy_api.wait(comfy_api.queue(api), poll=3)
    err = comfy_api.error_text(entry)
    if err:
        print("ERROR", err)
        return
    for out in entry["outputs"].values():
        for key in ("images", "videos", "gifs", "animated"):
            files = out.get(key)
            for f in files if isinstance(files, list) else []:
                if isinstance(f, dict) and "filename" in f:
                    dst = comfy_api.fetch_output(f, comfy_api.LOCAL_OUT / f"{a.tag}{Path(f['filename']).suffix}")
                    print(f"{dst}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
