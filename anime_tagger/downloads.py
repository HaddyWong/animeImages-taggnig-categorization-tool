"""Download the PixAI Tagger model weights into models/pixai-tagger-v1.0.

Uses huggingface_hub.snapshot_download from the official Hugging Face Hub by
default; pass --mirror to use hf-mirror.com, or set HF_ENDPOINT yourself.
"""
import argparse
import os
import sys
from pathlib import Path

from .constants import PROJECT_ROOT

BASE_DIR = PROJECT_ROOT
MODEL_ID = "pixai-labs/pixai-tagger-v1.0"
MODEL_DIR = BASE_DIR / "models" / "pixai-tagger-v1.0"
REQUIRED = ("config.json", "model.safetensors", "preprocessor_config.json", "tagger_pipeline.py")

MSG = {
    "zh": {
        "skip": "模型权重已存在，跳过下载：{dir}",
        "start": "正在下载模型权重：{id}\n目标目录：{dir}\n源：{endpoint}",
        "done": "模型权重下载完成：{dir}",
        "missing": "下载完成但缺少关键文件：{files}",
        "error": "下载失败：{err}\n请检查网络/代理，或加 --mirror 使用镜像源重试。",
        "force": "已指定 --force，将重新校验并下载。",
    },
    "en": {
        "skip": "Model weights already present, skipping: {dir}",
        "start": "Downloading model weights: {id}\nTarget: {dir}\nSource: {endpoint}",
        "done": "Model weights ready: {dir}",
        "missing": "Download finished but required files are missing: {files}",
        "error": "Download failed: {err}\nCheck your network/proxy, or retry with --mirror.",
        "force": "--force specified; re-checking and downloading.",
    },
}


def complete():
    return all((MODEL_DIR / name).is_file() and (MODEL_DIR / name).stat().st_size > 0
               for name in REQUIRED)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", choices=("zh", "en"), default="zh", help="console output language")
    ap.add_argument("--mirror", action="store_true", help="use https://hf-mirror.com instead of Hugging Face")
    ap.add_argument("--force", action="store_true", help="re-download even if weights exist")
    args = ap.parse_args()
    M = MSG[args.lang]

    if args.mirror:
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    if args.force:
        print(M["force"], flush=True)
    if complete() and not args.force:
        print(M["skip"].format(dir=MODEL_DIR), flush=True)
        return 0

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    endpoint = os.environ.get("HF_ENDPOINT", "https://huggingface.co")
    print(M["start"].format(id=MODEL_ID, dir=MODEL_DIR, endpoint=endpoint), flush=True)
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(
            repo_id=MODEL_ID,
            repo_type="model",
            local_dir=str(MODEL_DIR),
        )
    except Exception as exc:
        print(M["error"].format(err=exc), file=sys.stderr, flush=True)
        return 1

    if not complete():
        missing = ", ".join(n for n in REQUIRED if not (MODEL_DIR / n).is_file())
        print(M["missing"].format(files=missing), file=sys.stderr, flush=True)
        return 1
    print(M["done"].format(dir=MODEL_DIR), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
