"""Batch text-to-image with Z-Image-Turbo through the ComfyUI API (stdlib only).

  python zimage_gen.py prompt.txt --w 1536 --h 1152 --seeds 1 2 3 --tag test

Queues one image per seed and copies the results to COMFY_OUT (default ./out)
as <tag>_s<seed>.png. Needs these files in your ComfyUI models folders (names can
be changed with --unet / --clip / --vae):
  diffusion_models/z_image_turbo_int8_convrot.safetensors
  text_encoders/qwen_3_4b_fp8_mixed.safetensors
  vae/ae.safetensors
"""
import argparse
import time
from pathlib import Path

import comfy_api


def workflow(a, prompt, seed):
    return {
        "28": {"class_type": "UNETLoader", "inputs": {"unet_name": a.unet, "weight_dtype": "default"}},
        "30": {"class_type": "CLIPLoader", "inputs": {"clip_name": a.clip, "type": "lumina2", "device": "default"}},
        "29": {"class_type": "VAELoader", "inputs": {"vae_name": a.vae}},
        "11": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["28", 0], "shift": a.shift}},
        "27": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["30", 0], "text": prompt}},
        "33": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["27", 0]}},
        "13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": a.w, "height": a.h, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {
            "model": ["11", 0], "positive": ["27", 0], "negative": ["33", 0], "latent_image": ["13", 0],
            "seed": seed, "steps": a.steps, "cfg": 1, "sampler_name": "res_multistep",
            "scheduler": "simple", "denoise": 1}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["29", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"toolkit/{a.tag}"}},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt_file", help="UTF-8 text file with the prompt")
    p.add_argument("--w", type=int, default=1536)
    p.add_argument("--h", type=int, default=1152)
    p.add_argument("--seeds", type=int, nargs="+", default=[1])
    p.add_argument("--steps", type=int, default=8)
    p.add_argument("--shift", type=float, default=3)
    p.add_argument("--tag", default="gen", help="output name prefix")
    p.add_argument("--unet", default="z_image_turbo_int8_convrot.safetensors")
    p.add_argument("--clip", default="qwen_3_4b_fp8_mixed.safetensors")
    p.add_argument("--vae", default="ae.safetensors")
    a = p.parse_args()
    prompt = Path(a.prompt_file).read_text(encoding="utf-8").strip()

    ids = [(s, comfy_api.queue(workflow(a, prompt, s))) for s in a.seeds]
    t0 = time.time()
    for s, pid in ids:
        entry = comfy_api.wait(pid)
        err = comfy_api.error_text(entry, 800)
        if err:
            print(f"seed {s}: ERROR {err}")
            continue
        for img in entry["outputs"]["9"]["images"]:
            dst = comfy_api.fetch_output(img, comfy_api.LOCAL_OUT / f"{a.tag}_s{s}.png")
            print(f"seed {s}: {dst}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
