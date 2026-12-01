"""Shared helpers for talking to a local ComfyUI server (stdlib only).

Environment:
  COMFY_HOST    ComfyUI URL (default http://127.0.0.1:8188)
  COMFY_DIR     ComfyUI folder that contains output/ and user/ (needed to copy results)
  COMFY_OUT     where finished files are copied (default ./out)
"""
import json
import os
import shutil
import time
import urllib.request
from pathlib import Path

HOST = os.environ.get("COMFY_HOST", "http://127.0.0.1:8188").rstrip("/")
COMFY_DIR = Path(os.environ["COMFY_DIR"]) if os.environ.get("COMFY_DIR") else None
LOCAL_OUT = Path(os.environ.get("COMFY_OUT", "out"))


def request(path, payload=None):
    """GET (payload None) or POST JSON to the ComfyUI API and return the JSON reply."""
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def queue(api_workflow):
    """Queue an API-format workflow and return its prompt_id."""
    return request("/prompt", {"prompt": api_workflow})["prompt_id"]


def wait(prompt_id, poll=1.0):
    """Block until ComfyUI has a history entry for prompt_id and return it."""
    while True:
        hist = request(f"/history/{prompt_id}")
        if prompt_id in hist:
            return hist[prompt_id]
        time.sleep(poll)


def error_text(entry, limit=2000):
    """Return the error messages of a failed run, or None if it succeeded."""
    status = entry.get("status", {})
    if status.get("status_str") != "error":
        return None
    msgs = [m for m in status.get("messages", []) if m[0] == "execution_error"] or status
    return json.dumps(msgs, ensure_ascii=False)[:limit]


def upload_image(path):
    """Upload a local image to ComfyUI's input folder and return the stored name."""
    boundary = "----localaitoolkit"
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; "
            f"filename=\"{Path(path).name}\"\r\nContent-Type: image/png\r\n\r\n").encode()
    tail = (f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\n"
            f"true\r\n--{boundary}--\r\n").encode()
    req = urllib.request.Request(HOST + "/upload/image", data=head + Path(path).read_bytes() + tail,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["name"]


def fetch_output(file_info, dst):
    """Save one output file (an entry from a node's outputs) to dst.

    Copies from COMFY_DIR/output when COMFY_DIR is set, otherwise downloads it
    through the /view endpoint, so it also works with a remote ComfyUI.
    """
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if COMFY_DIR:
        src = COMFY_DIR / "output" / file_info.get("subfolder", "") / file_info["filename"]
        shutil.copy(src, dst)
        return dst
    from urllib.parse import urlencode
    query = urlencode({"filename": file_info["filename"], "subfolder": file_info.get("subfolder", ""),
                       "type": file_info.get("type", "output")})
    with urllib.request.urlopen(f"{HOST}/view?{query}") as r, open(dst, "wb") as fh:
        shutil.copyfileobj(r, fh)
    return dst
