"""Call a local Ollama model from the command line (stdlib only).

Environment:
  OLLAMA_HOST   Ollama URL (default http://127.0.0.1:11434)
  OLLAMA_MODEL  default model (default qwen2.5:14b)

Examples:
  python ollama_ask.py "用一句話介紹台北"
  python ollama_ask.py -m deepseek-r1:14b "1+1=?"
  python ollama_ask.py -m qwen2.5vl -i photo.jpg "描述這張圖"
  python ollama_ask.py -f input.txt -s "請摘要以下內容" -o summary.txt
  python ollama_ask.py --list
"""
import argparse
import base64
import json
import os
import sys
import urllib.request

def resolve_host(value):
    """Turn an OLLAMA_HOST value into a URL a client can connect to.

    OLLAMA_HOST is also the *server's* bind address, so it is often set to
    0.0.0.0 (listen everywhere), which is not a connectable address. Like the
    official ollama CLI, map wildcard hosts to loopback and fill in the default
    scheme and port. 127.0.0.1 rather than localhost: on some Windows setups
    localhost resolves to ::1 first while Ollama only listens on IPv4.
    """
    value = (value or "").strip().rstrip("/")
    if not value:
        return "http://127.0.0.1:11434"
    scheme, default_port = "http", "11434"
    if "://" in value:
        scheme, value = value.split("://", 1)
        default_port = {"http": "80", "https": "443"}.get(scheme, "11434")
    host, _, port = value.rpartition(":") if value.count(":") == 1 else (value, "", "")
    if not host:
        host, port = port, ""
    if host in ("0.0.0.0", "::", "[::]", ""):
        host = "127.0.0.1"
    return f"{scheme}://{host}:{port or default_port}"


HOST = resolve_host(os.environ.get("OLLAMA_HOST"))
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:14b")


def call(path, payload=None, timeout=600):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt", nargs="?", default="")
    p.add_argument("-m", "--model", default=DEFAULT_MODEL)
    p.add_argument("-s", "--system", help="system prompt")
    p.add_argument("-f", "--file", action="append", default=[],
                   help="text file appended to the prompt (repeatable)")
    p.add_argument("-i", "--image", action="append", default=[],
                   help="image file for vision models (repeatable)")
    p.add_argument("-o", "--out", help="write the answer to this file")
    p.add_argument("-t", "--temperature", type=float)
    p.add_argument("--ctx", type=int, help="context window (num_ctx)")
    p.add_argument("--think", action="store_true",
                   help="keep <think> output from reasoning models")
    p.add_argument("--list", action="store_true", help="list installed models")
    a = p.parse_args()

    if a.list:
        for m in call("/api/tags")["models"]:
            d = m["details"]
            print(f'{m["name"]:28} {d["parameter_size"]:>7}  {",".join(m.get("capabilities", []))}')
        return

    prompt = a.prompt
    for path in a.file:
        with open(path, encoding="utf-8") as fh:
            prompt += "\n\n" + fh.read()
    if not prompt and not sys.stdin.isatty():
        prompt = sys.stdin.buffer.read().decode("utf-8")
    if not prompt:
        p.error("no prompt given")

    msg = {"role": "user", "content": prompt}
    if a.image:
        images = []
        for x in a.image:
            with open(x, "rb") as fh:
                images.append(base64.b64encode(fh.read()).decode())
        msg["images"] = images
    messages = ([{"role": "system", "content": a.system}] if a.system else []) + [msg]

    options = {}
    if a.temperature is not None:
        options["temperature"] = a.temperature
    if a.ctx:
        options["num_ctx"] = a.ctx
    payload = {"model": a.model, "messages": messages, "stream": False, "options": options}
    if a.think:
        payload["think"] = True

    res = call("/api/chat", payload)
    m = res["message"]
    text = m.get("content", "")
    if a.think and m.get("thinking"):
        text = f"<think>\n{m['thinking']}\n</think>\n{text}"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        secs = res.get("total_duration", 0) / 1e9
        print(f"wrote {a.out} ({len(text)} chars, {secs:.1f}s, {a.model})")
    else:
        print(text)


if __name__ == "__main__":
    main()
