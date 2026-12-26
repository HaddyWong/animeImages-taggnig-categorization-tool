"""GPU hardware / driver dependency detection and optional GPU runtime installation.

Runs on Windows with the portable Python. Keeps the CPU environment (`python\\`)
untouched and installs GPU-enabled PyTorch into a separate `python_gpu\\` folder,
so users can freely choose CPU or GPU mode in the review workbench.
"""
import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CPU_PY = PROJECT_ROOT / "python" / "python.exe"
GPU_PY_DIR = PROJECT_ROOT / "python_gpu"
GPU_PY = GPU_PY_DIR / "python.exe"
DOWNLOAD_DIR = PROJECT_ROOT / "downloads"
GET_PIP = "https://bootstrap.pypa.io/get-pip.py"
PYPI = "https://pypi.org/simple"
CUDA_INDEX = "https://download.pytorch.org/whl/cu128"
AMD_ROCM_BASE = "https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1"
AMD_HIP_SDK_URL = (
    "https://download.amd.com/developer/eula/rocm-hub/"
    "AMD-Software-PRO-Edition-26.Q3-Win11-For-HIP.exe"
)
AMD_ROCM_FILES = [
    "rocm_sdk_core-7.2.1-py3-none-win_amd64.whl",
    "rocm_sdk_devel-7.2.1-py3-none-win_amd64.whl",
    "rocm_sdk_libraries_custom-7.2.1-py3-none-win_amd64.whl",
    "rocm-7.2.1.tar.gz",
    "torch-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl",
    "torchvision-0.24.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl",
]
HIP_DLLS = ("amdhip64_7.dll", "amdhip64_6.dll", "amdhip64.dll")
NVIDIA_DLLS = ("nvcuda.dll", "nvml.dll")
REQ_FILE = PROJECT_ROOT / "requirements.txt"

MSG = {
    "zh": {
        "no_gpu": "未检测到 NVIDIA / AMD 独立或集成显卡，继续使用 CPU 模式。",
        "nvidia_ok": "已检测到 NVIDIA 显卡及驱动依赖（{detail}），可安装 CUDA 版 torch 启用 GPU 模式。",
        "nvidia_no_driver": "检测到 NVIDIA 显卡，但缺少驱动依赖（nvidia-smi / nvcuda.dll）；请先安装官方 NVIDIA 驱动。",
        "amd_ok": "已检测到 AMD 显卡及 HIP/ROCm 运行时（{detail}），可安装 ROCm 版 torch 启用 GPU 模式。",
        "amd_no_driver": "检测到 AMD 显卡，但缺少 HIP/ROCm 运行时（amdhip64*.dll）；需要安装 AMD HIP SDK / Adrenalin 26.2.2+ 驱动。",
        "cpu_ready": "便携 CPU 环境就绪：{ver}",
        "gpu_ready": "GPU 环境就绪：{ver}（HIP {hip} / CUDA {cuda}，可用={ok}）",
        "gpu_missing": "尚未安装 GPU 版 Python 环境（python_gpu）；可运行 安装GPU依赖.bat 安装。",
        "downloading": "下载：{url}",
        "download_done": "已保存到：{path}",
        "driver_downloaded": "驱动安装包已下载到：{path}\n请以管理员权限运行（支持 -install 静默参数），安装完成后重新运行本脚本。",
        "install_cmd": "管理员静默安装命令：powershell -NoProfile -Command \"Start-Process '{path}' -ArgumentList '-install','-install-log','{log}' -NoNewWindow -Wait\"",
        "install_start": "正在安装 {vendor} GPU 依赖到 {dir} ...",
        "install_done": "GPU 依赖安装完成。请在复核台顶部选择「GPU 模式」。",
        "install_fail": "GPU 依赖安装失败：{err}",
        "verify_fail": "GPU 环境已安装但 torch.cuda.is_available() 为 False；请确认显卡驱动版本与 GPU 匹配。",
    },
    "en": {
        "no_gpu": "No NVIDIA / AMD GPU detected; staying in CPU mode.",
        "nvidia_ok": "NVIDIA GPU and driver dependencies detected ({detail}); CUDA torch can enable GPU mode.",
        "nvidia_no_driver": "NVIDIA GPU detected but driver dependencies are missing (nvidia-smi / nvcuda.dll); install the official NVIDIA driver first.",
        "amd_ok": "AMD GPU and HIP/ROCm runtime detected ({detail}); ROCm torch can enable GPU mode.",
        "amd_no_driver": "AMD GPU detected but HIP/ROCm runtime is missing (amdhip64*.dll); AMD HIP SDK / Adrenalin 26.2.2+ driver is required.",
        "cpu_ready": "Portable CPU environment ready: {ver}",
        "gpu_ready": "GPU environment ready: {ver} (HIP {hip} / CUDA {cuda}, available={ok})",
        "gpu_missing": "GPU Python environment (python_gpu) not installed yet; run install_gpu_deps.bat to install it.",
        "downloading": "Downloading: {url}",
        "download_done": "Saved to: {path}",
        "driver_downloaded": "Driver installer downloaded to: {path}\nRun it as Administrator (supports -install silent switch), then rerun this script.",
        "install_cmd": "Elevated silent install: powershell -NoProfile -Command \"Start-Process '{path}' -ArgumentList '-install','-install-log','{log}' -NoNewWindow -Wait\"",
        "install_start": "Installing {vendor} GPU dependencies into {dir} ...",
        "install_done": "GPU dependencies installed. Select 'GPU mode' in the workbench header.",
        "install_fail": "GPU dependency installation failed: {err}",
        "verify_fail": "GPU environment installed but torch.cuda.is_available() is False; check that the display driver matches the GPU.",
    },
}


def run(cmd, timeout=180, check=False):
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, check=check)


def detect_gpus():
    """Return [{'name': ..., 'vendor': 'nvidia'|'amd'|'other', 'driver': ...}]."""
    ps = (
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name,DriverVersion | ConvertTo-Json -Compress"
    )
    try:
        res = run(["powershell", "-NoProfile", "-Command", ps], timeout=30)
        data = json.loads(res.stdout.strip() or "[]")
        if isinstance(data, dict):
            data = [data]
    except Exception:
        data = []
    out = []
    for item in data:
        name = str(item.get("Name") or "")
        low = name.lower()
        vendor = "nvidia" if "nvidia" in low else ("amd" if ("amd" in low or "radeon" in low) else "other")
        out.append({"name": name, "vendor": vendor, "driver": str(item.get("DriverVersion") or "")})
    return out


def _find_files(roots, names, recursive=False):
    found = []
    for root in roots:
        if not root or not root.exists():
            continue
        for name in names:
            if recursive:
                found += [str(p) for p in root.rglob(name)]
            else:
                p = root / name
                if p.is_file():
                    found.append(str(p))
    return found


def detect_driver_deps():
    """Check OS-level driver dependencies for NVIDIA and AMD."""
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    nvidia_dlls = _find_files([system32], NVIDIA_DLLS)
    smi = shutil.which("nvidia-smi")
    nv_version = ""
    if smi:
        try:
            res = run([smi, "--query-gpu=driver_version", "--format=csv,noheader"], timeout=15)
            nv_version = res.stdout.strip().splitlines()[0].strip() if res.stdout.strip() else ""
        except Exception:
            pass
    nvidia = {
        "dlls": nvidia_dlls,
        "nvidia_smi": smi or "",
        "driver_version": nv_version,
        "ready": bool(nvidia_dlls or smi),
        "detail": nv_version or (nvidia_dlls[0] if nvidia_dlls else ""),
    }

    hip_roots = [system32, Path(os.environ.get("HIP_PATH", "")) if os.environ.get("HIP_PATH") else None,
                 Path(os.environ.get("ROCM_PATH", "")) if os.environ.get("ROCM_PATH") else None,
                 Path(os.environ.get("ROCM_HOME", "")) if os.environ.get("ROCM_HOME") else None,
                 Path(r"C:\Program Files\AMD\ROCm")]
    hip_dlls = _find_files(hip_roots, HIP_DLLS, recursive=True)
    hip_dlls += _find_files([GPU_PY_DIR / "Lib" / "site-packages" / "_rocm_sdk_core" / "bin"], HIP_DLLS)
    amd = {
        "dlls": sorted(set(hip_dlls)),
        "hip_path": os.environ.get("HIP_PATH") or os.environ.get("ROCM_PATH") or "",
        "ready": bool(hip_dlls),
        "detail": (Path(sorted(set(hip_dlls))[0]).name if hip_dlls else ""),
    }
    return {"nvidia": nvidia, "amd": amd}


def probe_torch(python_exe):
    """Probe a Python interpreter for its torch build and GPU availability."""
    if not Path(python_exe).is_file():
        return {"present": False, "ok": False, "version": "", "hip": None,
                "cuda": None, "available": False, "device": ""}
    code = (
        "import json,torch;"
        "print(json.dumps({'version':torch.__version__,"
        "'hip':getattr(torch.version,'hip',None),"
        "'cuda':getattr(torch.version,'cuda',None),"
        "'available':bool(torch.cuda.is_available()),"
        "'device':torch.cuda.get_device_name(0) if torch.cuda.is_available() else ''}))"
    )
    try:
        res = run([str(python_exe), "-c", code], timeout=60)
        if res.returncode != 0:
            return {"present": True, "ok": False, "version": "", "hip": None,
                    "cuda": None, "available": False, "device": "", "error": res.stderr.strip()[-300:]}
        info = json.loads(res.stdout.strip().splitlines()[-1])
        info.update({"present": True, "ok": True})
        return info
    except Exception as e:
        return {"present": True, "ok": False, "version": "", "hip": None,
                "cuda": None, "available": False, "device": "", "error": str(e)}


def status(lang="zh"):
    """Combined status report used by both CLI and the review workbench API."""
    m = MSG.get(lang, MSG["zh"])
    gpus = detect_gpus()
    drivers = detect_driver_deps()
    cpu_torch = probe_torch(CPU_PY if CPU_PY.is_file() else sys.executable)
    gpu_torch = probe_torch(GPU_PY)
    vendors = [g["vendor"] for g in gpus if g["vendor"] in ("nvidia", "amd")]
    messages = []
    if not vendors:
        messages.append(m["no_gpu"])
    else:
        for v in ("nvidia", "amd"):
            if v not in vendors:
                continue
            d = drivers[v]
            if d["ready"]:
                messages.append(m[v + "_ok"].format(detail=d["detail"]))
            else:
                messages.append(m[v + "_no_driver"])
    messages.append(m["cpu_ready"].format(ver=cpu_torch.get("version") or "?"))
    if gpu_torch["ok"]:
        messages.append(m["gpu_ready"].format(
            ver=gpu_torch["version"], hip=gpu_torch["hip"],
            cuda=gpu_torch["cuda"], ok=gpu_torch["available"]))
    else:
        messages.append(m["gpu_missing"])
    gpu_ready = bool(gpu_torch["ok"] and gpu_torch["available"]
                     and any(drivers[v]["ready"] for v in vendors))
    return {
        "gpus": gpus,
        "vendors": sorted(set(vendors)),
        "drivers": drivers,
        "cpu_torch": cpu_torch,
        "gpu_python": str(GPU_PY) if GPU_PY.is_file() else "",
        "gpu_torch": gpu_torch,
        "gpu_ready": gpu_ready,
        "messages": messages,
        "urls": {"amd_hip_sdk": AMD_HIP_SDK_URL, "amd_rocm_index": AMD_ROCM_BASE,
                 "pytorch_cuda_index": CUDA_INDEX},
    }


def download_file(url, dest, log=print):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        log("SKIP " + str(dest))
        return str(dest)
    tmp = dest.with_name(dest.name + ".part")
    log("DOWNLOAD " + url)
    req = urllib.request.Request(url, headers={"User-Agent": "comfyui-tagger-gpu-setup"})
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(dest)
    log("SAVED " + str(dest))
    return str(dest)


def _bootstrap_pip(py):
    pt = Path(py).parent / "Lib" / "site-packages"
    pt.mkdir(parents=True, exist_ok=True)
    res = run([str(py), "-m", "pip", "--version"], timeout=30)
    if res.returncode == 0:
        return
    get_pip = DOWNLOAD_DIR / "get-pip.py"
    download_file(GET_PIP, get_pip)
    run([str(py), str(get_pip), "--index-url", PYPI, "--disable-pip-version-check",
         "--no-warn-script-location"], timeout=300, check=True)


def prepare_gpu_python(log=print):
    """Create an isolated `python_gpu` copy of the embedded interpreter (no CPU torch)."""
    src = CPU_PY.parent
    if not src.is_dir():
        raise RuntimeError("Embedded Python not found: %s" % src)
    GPU_PY_DIR.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name in ("Lib", "__pycache__"):
            continue
        dst = GPU_PY_DIR / item.name
        if item.is_file() and (not dst.is_file() or dst.stat().st_size != item.stat().st_size):
            shutil.copy2(item, dst)
    pth = GPU_PY_DIR / "python312._pth"
    pth.write_text("python312.zip\n.\nLib\\site-packages\nimport site\n", encoding="ascii")
    (GPU_PY_DIR / "Lib" / "site-packages").mkdir(parents=True, exist_ok=True)
    _bootstrap_pip(GPU_PY)
    return GPU_PY


def _pip(py, args, log=print):
    cmd = [str(py), "-m", "pip", "install", "--disable-pip-version-check",
           "--no-warn-script-location"] + args
    log("PIP " + " ".join(args))
    res = run(cmd, timeout=1800)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or "pip failed").strip()[-600:])
    return res.stdout.strip()


def download_driver_installer(vendor, log=print):
    """Download the official driver / HIP SDK installer to `downloads\\`."""
    m = MSG["zh"]
    if vendor == "amd":
        exe = DOWNLOAD_DIR / AMD_HIP_SDK_URL.rsplit("/", 1)[-1]
        download_file(AMD_HIP_SDK_URL, exe, log=log)
        log_file = DOWNLOAD_DIR / "amd_hip_sdk_install.log"
        print(m["driver_downloaded"].format(path=exe))
        print(m["install_cmd"].format(path=exe, log=log_file))
        return str(exe)
    if vendor == "nvidia":
        # NVIDIA driver packages are model/OS specific; point to the official auto-detect page.
        url = "https://www.nvidia.com/en-us/drivers/"
        print(m["nvidia_no_driver"])
        print("NVIDIA driver download: " + url)
        return url
    return ""


def install_gpu(vendor=None, install_driver=False, lang="zh", log=print):
    """Install GPU PyTorch into python_gpu; optionally fetch/launch the driver installer."""
    m = MSG.get(lang, MSG["zh"])
    st = status(lang)
    if not vendor:
        vendors = st["vendors"]
        if not vendors:
            print(m["no_gpu"])
            return {"ok": False, "reason": "no_gpu"}
        vendor = ("nvidia" if "nvidia" in vendors else "amd")
    driver = st["drivers"].get(vendor, {})
    if not driver.get("ready") and install_driver:
        download_driver_installer(vendor, log=log)
    py = prepare_gpu_python(log=log)
    print(m["install_start"].format(vendor=vendor.upper(), dir=GPU_PY_DIR))
    if vendor == "amd":
        wheels = [AMD_ROCM_BASE + "/" + f for f in AMD_ROCM_FILES]
        _pip(py, ["--no-cache-dir"] + wheels + ["--index-url", PYPI], log=log)
        _pip(py, ["--no-cache-dir", "-r", str(REQ_FILE), "--index-url", PYPI], log=log)
    elif vendor == "nvidia":
        _pip(py, ["--no-cache-dir", "--index-url", CUDA_INDEX,
                  "torch==2.9.1+cu128", "torchvision==0.24.1+cu128"], log=log)
        _pip(py, ["--no-cache-dir", "-r", str(REQ_FILE), "--index-url", PYPI], log=log)
    else:
        raise RuntimeError("Unsupported GPU vendor: %s" % vendor)
    result = probe_torch(py)
    if not result["ok"] or not result["available"]:
        print(m["verify_fail"])
        return {"ok": False, "torch": result}
    print(m["install_done"])
    return {"ok": True, "torch": result}


def main():
    ap = argparse.ArgumentParser(description="Detect GPU driver dependencies and install GPU runtime")
    ap.add_argument("--check", action="store_true", help="print human-readable status (default)")
    ap.add_argument("--status-json", action="store_true", help="print machine-readable status JSON")
    ap.add_argument("--install", action="store_true", help="install GPU PyTorch into python_gpu")
    ap.add_argument("--vendor", choices=("nvidia", "amd"), default="")
    ap.add_argument("--install-driver", action="store_true",
                    help="also download the official driver / HIP SDK installer when dependencies are missing")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh")
    args = ap.parse_args()
    if args.status_json:
        print(json.dumps(status(args.lang), ensure_ascii=False, indent=2))
        return 0
    st = status(args.lang)
    for line in st["messages"]:
        print(line)
    if args.install:
        try:
            result = install_gpu(vendor=args.vendor or None,
                                 install_driver=args.install_driver, lang=args.lang)
            return 0 if result["ok"] else 1
        except Exception as e:
            print(MSG[args.lang]["install_fail"].format(err=e))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
