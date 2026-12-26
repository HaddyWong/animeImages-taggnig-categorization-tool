"""Local CSV + image review workbench for anime dataset curation.

Zero third-party dependencies beyond Pillow (already in the tagger venv).
Launch:
    python.exe review_gui.py --port 8765
Then open http://127.0.0.1:8765 in a browser, import a CSV, and review.
"""
import argparse
import csv
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageOps

from . import db as tagger_db
from . import gpu_setup
from .constants import IMAGE_EXTS, PROJECT_ROOT

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

BASE_DIR = PROJECT_ROOT
DEFAULT_DATA_DIR = BASE_DIR / "data"
DEFAULT_TAG_DIR = DEFAULT_DATA_DIR / "tagged"
TAG_DIR = DEFAULT_TAG_DIR
THUMB_DIR = DEFAULT_DATA_DIR / "thumbs"
RAW_DIR = DEFAULT_DATA_DIR / "raw"
ARCHIVE_DIR = DEFAULT_DATA_DIR / "archived"
ARCHIVE_LOG = ARCHIVE_DIR / "_archive_log.jsonl"
DB_CONN = None
DB_PATH = None
DB_LOCK = threading.Lock()
GPU_INFO = {"backend": "cpu", "python": "", "torch": "", "detail": "未检测到可用 GPU 环境"}
GPU_MODE = "auto"
GPU_INSTALL_STATE = {"running": False, "message": ""}
TAG_STATE = {"running": False, "lines": [], "out": "", "error": ""}


def gpu_mode_file():
    return (BASE_DIR / "data" / "gpu_mode.txt")


def load_gpu_mode():
    try:
        v = gpu_mode_file().read_text(encoding="utf-8").strip()
        return v if v in ("auto", "cpu", "gpu") else "auto"
    except Exception:
        return "auto"


def save_gpu_mode(mode):
    global GPU_MODE
    if mode not in ("auto", "cpu", "gpu"):
        raise ValueError("bad gpu mode")
    GPU_MODE = mode
    p = gpu_mode_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(mode, encoding="utf-8")
    return mode
ARCHIVE_LOCK = threading.Lock()
SAFE_NAME = re.compile(r"^[A-Za-z0-9_\-\.]+$")
LANG = "zh"

HTML = r"""<!doctype html>
<html lang="%%INIT_LANG%%">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0a0e15">
<title>Curation Studio · 数据集复核台</title>
<style>
/* ============ Curation Studio design system ============ */
:root{
  color-scheme:dark;
  --bg:#0a0e15;
  --bg-grad:radial-gradient(1100px 620px at 12% -12%,rgba(83,105,210,.16),transparent 62%),radial-gradient(900px 560px at 105% -5%,rgba(150,86,190,.13),transparent 58%),#0a0e15;
  --panel:#111826; --panel-glass:rgba(17,24,38,.86); --panel-2:#151d2c;
  --card:#182130; --card-hi:#1d2839; --stage:#0c111b;
  --border:#283449; --border-soft:#212c3d;
  --fg:#eef3fb; --muted:#98a6bd; --faint:#6b7a94;
  --ok:#3ddb96; --warn:#f3bd55; --bad:#f3778b;
  --accent:#8097ff; --accent-2:#5cd4e6;
  --grad:linear-gradient(135deg,#7189ff,#a574ff);
  --shadow:0 16px 42px rgba(0,0,0,.46);
  --r:12px; --ch:32px;
}
body.light{
  color-scheme:light;
  --bg:#f3f6fc;
  --bg-grad:radial-gradient(1100px 620px at 12% -12%,rgba(120,145,255,.14),transparent 62%),radial-gradient(900px 560px at 105% -5%,rgba(190,130,240,.10),transparent 58%),#f3f6fc;
  --panel:#fff; --panel-glass:rgba(255,255,255,.88); --panel-2:#f8fafd;
  --card:#fff; --card-hi:#f3f7ff; --stage:#e7edf7;
  --border:#dce4f1; --border-soft:#e8eef7;
  --fg:#182338; --muted:#61708b; --faint:#8b98ae;
  --ok:#12996a; --warn:#bd8110; --bad:#d4495f;
  --accent:#4c63e6; --accent-2:#0e9cb5;
  --shadow:0 14px 34px rgba(30,50,90,.13);
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--bg-grad);background-attachment:fixed;color:var(--fg);
  font:13.5px/1.55 "Inter","Segoe UI Variable","Segoe UI","Microsoft YaHei",system-ui,sans-serif;
  -webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
::-webkit-scrollbar{width:10px;height:10px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--border);border:3px solid transparent;background-clip:padding-box;border-radius:10px}
::-webkit-scrollbar-thumb:hover{background:var(--faint);border:3px solid transparent;background-clip:padding-box}
button,select,input{height:var(--ch);background:var(--panel-2);color:var(--fg);border:1px solid var(--border);
  border-radius:9px;padding:0 10px;font:inherit;font-size:12.5px;cursor:pointer}
button,select,input,.navitem,.card,.badge{transition:background-color .16s ease,border-color .16s ease,color .16s ease,transform .12s ease,box-shadow .18s ease,filter .16s ease}
button:hover,select:hover{border-color:var(--accent)}
button:active{transform:scale(.97)}
button:disabled{opacity:.42;cursor:default}
button:focus-visible,select:focus-visible,input:focus-visible{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px rgba(128,151,255,.28)}
button.primary{background:var(--grad);border-color:transparent;color:#fff;font-weight:650;box-shadow:0 4px 14px rgba(113,137,255,.32)}
button.primary:hover{border-color:transparent;filter:brightness(1.08)}
select{appearance:none;-webkit-appearance:none;padding-right:28px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2398a6bd' stroke-width='2.2' stroke-linecap='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 9px center;background-size:12px}
input[type=text]{min-width:180px;cursor:text}
input[type=text],input[type=number],input[type=date]{cursor:text}
input[type=checkbox]{height:auto;padding:0;accent-color:var(--accent);cursor:pointer}
input[type=file]{height:auto;padding:0;border:0;background:transparent;max-width:96px;font-size:12px;color:transparent}
input[type=file]::file-selector-button{height:var(--ch);margin-right:9px;padding:0 12px;border-radius:9px;border:1px solid var(--border);background:var(--panel-2);color:var(--fg);font:inherit;font-size:12.5px;cursor:pointer;transition:border-color .16s}
input[type=file]::file-selector-button:hover{border-color:var(--accent)}
.iconbtn{width:var(--ch);padding:0;display:inline-flex;align-items:center;justify-content:center;font-size:15px;line-height:1}

/* ---------- shell ---------- */
#layout{display:flex;height:100vh}
#maincol{flex:1;min-width:0;overflow-y:auto;scroll-behavior:smooth}
header{position:sticky;top:0;z-index:10;background:var(--panel-glass);backdrop-filter:blur(18px);border-bottom:1px solid var(--border)}
header .bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:12px 22px;border:0}
header .bar>*{flex:none}
.titlewrap{display:flex;align-items:baseline;gap:12px}
h1{font-size:19px;font-weight:700;letter-spacing:-.02em;margin:0}
.titlesub{font-size:10px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--faint)}
.pill{display:inline-flex;align-items:center;gap:8px;background:var(--panel-2);border:1px solid var(--border);border-radius:999px;padding:4px 12px;font-size:11.5px;color:var(--muted)}
.pill::before{content:'';width:6px;height:6px;border-radius:50%;background:var(--ok);box-shadow:0 0 0 3px rgba(61,219,150,.16)}
.pill b{color:var(--fg);font-weight:700}
#drop{border:1px dashed var(--border);border-radius:9px;padding:5px 13px;color:var(--muted);font-size:12px;cursor:pointer}
#drop:hover{color:var(--fg);border-color:var(--accent)}
#drop.over{border-color:var(--accent);color:var(--accent);background:rgba(128,151,255,.1)}
.bar-sep{width:1px;height:20px;background:var(--border);margin:0 4px}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:11px 14px}
.bar.collapsible,.view>.bar:not(.collapsible){margin:14px 24px 0;background:var(--panel-2);border:1px solid var(--border-soft);border-radius:var(--r);box-shadow:0 2px 10px rgba(0,0,0,.07)}
.bar.collapsible+.bar.collapsible{margin-top:10px}
.bar-label{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:700;letter-spacing:.04em;color:var(--accent);background:rgba(128,151,255,.12);border:1px solid rgba(128,151,255,.2);border-radius:7px;padding:3px 9px;margin-right:2px}
.bar-label::before{content:'';width:5px;height:5px;border-radius:2px;background:currentColor;opacity:.8}
body.light .bar-label{background:rgba(76,99,230,.09);border-color:rgba(76,99,230,.18)}
.stat{color:var(--muted);margin-left:auto;font-size:11.5px;flex-basis:100%;text-align:right;line-height:1.5}
.stat b{color:var(--fg)}
.k{color:var(--muted);font-size:11px}
#tagstatus{font-size:11px;color:var(--accent);max-width:360px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
body.tidy .collapsible{display:none!important}
body.tidy .chiprow{display:none!important}
body.tx-adv-collapsed .bar.txadvanced{display:none!important}
.advbtn{border-color:transparent;background:transparent;color:var(--accent);font-weight:650;font-size:12px}
.advbtn::after{content:'⌄';margin-left:5px;font-size:15px;line-height:1;display:inline-block;transition:transform .18s}
body.tx-adv-collapsed #txadvtoggle::after{transform:rotate(-90deg)}
body.tidy #tidy{color:var(--accent);border-color:var(--accent);font-weight:700}
/* ---- collapsible photo walls ---- */
.walltoggle{width:30px;height:30px;padding:0;display:inline-flex;align-items:center;justify-content:center;flex:none;color:var(--accent);background:rgba(128,151,255,.12);border:1px solid rgba(128,151,255,.2);border-radius:9px;cursor:pointer}
.walltoggle svg{width:16px;height:16px}
.walltoggle:hover{color:var(--fg);border-color:var(--accent)}
body.light .walltoggle{background:rgba(76,99,230,.09);border-color:rgba(76,99,230,.18)}
body.wall-photo-off #wallphoto,body.wall-tagx-off #walltagx{opacity:.62}
body:not(.wall-photo-off) #wallphoto,body:not(.wall-tagx-off) #walltagx{background:var(--grad);color:#fff;border-color:transparent}
body.wall-photo-off #grid,body.wall-tagx-off #tagxgrid{display:none}
.walltip{display:none}
body.wall-photo-off .walltip-photo,body.wall-tagx-off .walltip-tagx{display:inline}
.fchip:disabled{opacity:.45;cursor:not-allowed}

/* ---------- sidebar ---------- */
#sidewrap{flex:none;width:232px;min-width:150px;max-width:380px;display:flex;background:linear-gradient(180deg,rgba(21,29,45,.98),rgba(12,17,27,.98));border-right:1px solid var(--border);transition:width .22s cubic-bezier(.2,.7,.3,1)}
body.light #sidewrap{background:linear-gradient(180deg,#fff,#f6f9ff)}
#sidewrap.icons{width:58px!important;min-width:58px!important;max-width:58px!important}
#sidedrag{width:6px;flex:none;cursor:col-resize;background:transparent;transition:background .2s}
#sidedrag:hover,#sidedrag:active{background:var(--accent)}
#sidebar{flex:1;min-width:0;overflow:hidden auto;padding:18px 12px;display:flex;flex-direction:column}
.brand{display:flex;align-items:center;gap:11px;padding:4px 8px 20px;border-bottom:1px solid var(--border-soft);margin-bottom:16px}
.brandlogo{width:36px;height:36px;flex:none;border-radius:11px;background:var(--grad);display:flex;align-items:center;justify-content:center;box-shadow:0 6px 18px rgba(113,137,255,.35)}
.brandlogo svg{width:21px;height:21px;color:#fff}
.brandtext{display:flex;flex-direction:column;min-width:0}
.brandtext b{font-size:13px;font-weight:700;letter-spacing:-.01em;white-space:nowrap}
.brandtext small{font-size:10.5px;color:var(--faint);white-space:nowrap}
.sidehead{display:flex;align-items:center;justify-content:space-between;margin:0 6px 10px}
.sidetitle{font-size:10px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--faint)}
.sidehead button{width:26px;height:26px;padding:0;border-radius:8px;font-size:14px;color:var(--muted)}
.navitem{position:relative;display:flex;align-items:center;gap:11px;padding:10px 12px;border-radius:10px;cursor:pointer;font-size:13.5px;font-weight:600;color:var(--muted);margin-bottom:4px;user-select:none;white-space:nowrap;overflow:hidden}
.navitem .nico{width:20px;height:20px;flex:none;display:inline-flex;align-items:center;justify-content:center;color:var(--faint)}
.navitem .nico svg{width:18px;height:18px}
.navitem:hover{background:var(--card-hi);color:var(--fg)}
.navitem.active{background:linear-gradient(90deg,rgba(128,151,255,.18),rgba(128,151,255,.05));color:var(--fg)}
.navitem.active::before{content:'';position:absolute;left:0;top:9px;bottom:9px;width:3px;border-radius:0 3px 3px 0;background:var(--grad)}
.navitem.active .nico{color:var(--accent)}
#sidewrap.icons .nlbl,#sidewrap.icons .sidetitle,#sidewrap.icons .brandtext{display:none}
#sidewrap.icons .navitem{justify-content:center;padding:10px 0}
#sidewrap.icons .sidehead,#sidewrap.icons .brand{justify-content:center}
#sidewrap.icons .brand{padding:4px 0 20px}
.sidefoot{margin-top:auto;display:flex;align-items:center;gap:9px;padding:11px 10px;border:1px solid var(--border-soft);border-radius:10px;background:var(--panel-2)}
.sidefoot .livedot{width:7px;height:7px;flex:none;border-radius:50%;background:var(--ok);box-shadow:0 0 0 4px rgba(61,219,150,.13)}
.sidefoot div{display:flex;flex-direction:column;min-width:0}
.sidefoot b{font-size:9.5px;letter-spacing:.12em;font-weight:700;color:var(--muted)}
.sidefoot small{font-size:10px;color:var(--faint)}
#sidewrap.icons .sidefoot{justify-content:center;padding:11px 0}
#sidewrap.icons .sidefoot div{display:none}

/* ---------- views ---------- */
.view{display:none}
.view.active{display:block;animation:viewIn .28s cubic-bezier(.2,.7,.3,1)}
@keyframes viewIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.pagebody{padding:16px 24px 36px}
.pagebody h3{font-size:14px;margin:6px 0 14px}
.pagetable{width:100%;border-collapse:separate;border-spacing:0;background:var(--card);border:1px solid var(--border-soft);border-radius:var(--r);overflow:hidden}
.pagetable th,.pagetable td{padding:9px 12px;border-bottom:1px solid var(--border-soft);text-align:left;font-size:12px;word-break:break-all}
.pagetable th{color:var(--muted);font-size:10.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;background:var(--panel-2);position:sticky;top:0}
.pagetable tr:last-child td{border-bottom:0}
.pagetable tr:hover td{background:var(--card-hi)}
.empty{color:var(--muted);text-align:center;padding:70px 20px;grid-column:1/-1;font-size:13px}

/* ---------- card grid ---------- */
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(252px,1fr));gap:18px;padding:20px 24px 60px;align-items:start}
.card{background:var(--card);border:1px solid var(--border-soft);border-radius:14px;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 4px 14px rgba(0,0,0,.14)}
.card:hover{transform:translateY(-3px);border-color:var(--border);box-shadow:var(--shadow)}
.thumb{position:relative;height:242px;flex:none;min-height:242px;background:radial-gradient(120% 100% at 50% 0%,var(--card-hi),var(--stage));display:flex;align-items:center;justify-content:center;cursor:zoom-in;overflow:hidden;padding:8px}
.card.s-ok .thumb{box-shadow:inset 0 2px 0 var(--ok)}
.card.s-reject .thumb{box-shadow:inset 0 2px 0 var(--bad)}
.card.s-review .thumb{box-shadow:inset 0 2px 0 var(--warn)}
.thumb img{max-width:100%;max-height:100%;object-fit:contain;border-radius:6px;transition:transform .25s ease}
.thumb:hover img{transform:scale(1.025)}
.badge{position:absolute;top:10px;left:10px;padding:3px 9px;border-radius:999px;font-size:10.5px;font-weight:700;background:rgba(20,26,38,.8);backdrop-filter:blur(8px);border:1px solid rgba(255,255,255,.12);color:var(--fg);box-shadow:0 2px 8px rgba(0,0,0,.25)}
.badge.ok{background:rgba(24,120,84,.9);color:#d9ffeb;border-color:rgba(140,255,200,.25)}
.badge.review{background:rgba(140,100,28,.9);color:#ffedc9;border-color:rgba(255,215,130,.25)}
.badge.reject{background:rgba(150,45,62,.9);color:#ffd8de;border-color:rgba(255,160,175,.25)}
.badge.human{left:auto;right:10px;box-shadow:0 0 0 2px rgba(255,255,255,.2),0 2px 8px rgba(0,0,0,.25)}
.meta{padding:12px 14px 10px;display:flex;flex-direction:column;gap:5px;flex:1}
.name{font-size:10.5px;color:var(--faint);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.line{display:flex;gap:7px;align-items:baseline;flex-wrap:wrap}
.v{font-size:13px;font-weight:650}
.score{font-size:11px;color:var(--accent);font-weight:600}
.reason{color:var(--warn);font-size:11px}
.tags{color:var(--faint);font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rline{font-size:11px;color:var(--muted);line-height:1.5}
.rline b{color:var(--fg);font-weight:650}
.judge{display:inline-flex;font-size:10.5px;font-weight:600;padding:2px 8px;border-radius:6px;align-self:flex-start;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.judge.ok{background:rgba(61,219,150,.14);color:var(--ok)}
.judge.warn{background:rgba(243,189,85,.15);color:var(--warn)}
.judge.bad{background:rgba(243,119,139,.15);color:var(--bad)}
.judge.none{background:var(--border-soft);color:var(--muted)}
body.light .judge.ok{background:rgba(18,153,106,.12)}
body.light .judge.warn{background:rgba(189,129,16,.13)}
body.light .judge.bad{background:rgba(212,73,95,.12)}
.rbar{display:flex;height:7px;border-radius:6px;overflow:hidden;margin:6px 0;background:var(--border-soft)}
.rbar i{display:block;height:100%}
.acts{display:flex;gap:6px;padding:10px 12px;border-top:1px solid var(--border-soft);background:rgba(0,0,0,.07)}
body.light .acts{background:rgba(30,50,90,.025)}
.acts button{flex:1;height:30px;padding:0 4px;font-size:11.5px;font-weight:600;border-radius:8px}
.acts button.sel.ok,.racts button.sel.s,#mrating button.sel.s{background:var(--ok);border-color:transparent;color:var(--stage);box-shadow:0 3px 10px rgba(61,219,150,.25)}
.acts button.sel.reject,.racts button.sel.e,#mrating button.sel.e{background:var(--bad);border-color:transparent;color:var(--stage);box-shadow:0 3px 10px rgba(243,119,139,.25)}
.acts button.sel.review,.racts button.sel.q,#mrating button.sel.q{background:var(--warn);border-color:transparent;color:var(--stage);box-shadow:0 3px 10px rgba(243,189,85,.25)}
.racts{display:flex;gap:4px;align-items:center;padding:8px 12px;border-top:1px solid var(--border-soft)}
.racts button{flex:1;height:26px;padding:0 2px;font-size:11px;border-radius:7px}
.racts button.sel:not(.s):not(.q):not(.e){background:var(--accent);border-color:transparent;color:#fff}

/* ---------- modal ---------- */
#modal{position:fixed;inset:0;background:rgba(5,8,14,.78);backdrop-filter:blur(9px);display:none;z-index:30;align-items:center;justify-content:center;padding:24px}
body.light #modal{background:rgba(30,44,70,.55)}
#modal.show{display:flex;animation:fadeIn .2s ease}
@keyframes fadeIn{from{opacity:0}to{opacity:1}}
#mcontent{background:var(--panel);border:1px solid var(--border);border-radius:18px;width:min(88vw,1600px);height:88vh;display:flex;overflow:hidden;box-shadow:0 30px 80px rgba(0,0,0,.6)}
#mimgbox{flex:1;min-width:0;display:flex;align-items:center;justify-content:center;background:radial-gradient(120% 100% at 50% 0%,var(--card-hi),var(--stage));overflow:hidden;padding:16px}
#mimg{max-width:100%;max-height:100%;object-fit:contain;border-radius:8px}
#minfo{width:400px;flex:none;height:100%;display:flex;flex-direction:column;font-size:12.5px;border-left:1px solid var(--border)}
#mscroll{flex:1;min-height:0;overflow:auto;padding:20px}
#mscroll h2{font-size:16px;font-weight:700;margin:0 0 14px;letter-spacing:-.01em}
#mscroll table{width:100%;border-collapse:collapse}
#mscroll td{padding:6px 4px;border-bottom:1px solid var(--border-soft);vertical-align:top;word-break:break-all}
#mscroll td:first-child{color:var(--muted);width:116px}
#mfoot{flex:none;padding:14px 18px 18px;border-top:1px solid var(--border);background:var(--panel-2)}
#mrating{display:flex;gap:6px;align-items:center;margin-bottom:10px}
#mrating button{flex:1;height:30px;padding:0 2px;font-size:11.5px;border-radius:8px;white-space:nowrap}
#mrating button:last-child{flex:1.5;font-size:11px}
#mrating button.sel:not(.s):not(.q):not(.e){background:var(--accent);border-color:transparent;color:#fff}
#macts{display:flex;gap:6px;border-top:1px solid var(--border-soft);padding-top:12px}
#macts button{flex:1;height:34px;padding:0 2px;font-size:12px;font-weight:600;white-space:nowrap}
#macts button.sel.ok,#macts button.sel.reject,#macts button.sel.review{border-color:transparent;color:var(--stage)}
#macts button.sel.ok{background:var(--ok);box-shadow:0 3px 10px rgba(61,219,150,.25)}
#macts button.sel.reject{background:var(--bad);box-shadow:0 3px 10px rgba(243,119,139,.25)}
#macts button.sel.review{background:var(--warn);box-shadow:0 3px 10px rgba(243,189,85,.25)}
#mnav,.mnav{display:flex;gap:6px;margin-top:8px}
#mnav button,.mnav button{flex:1;height:28px;font-size:11px;padding:0 3px}
#close{position:absolute;top:16px;right:16px;z-index:2;border-radius:999px;padding:0 14px;background:rgba(20,26,38,.82);color:#fff;border-color:rgba(255,255,255,.16);backdrop-filter:blur(8px)}
body.light #close{background:rgba(255,255,255,.92);color:var(--fg);border-color:var(--border)}

/* ---------- panels ---------- */
.panelbox{margin:12px 24px 0;background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:14px 18px;display:none;max-height:280px;overflow:auto;font-size:12.5px;box-shadow:var(--shadow)}
.panelbox.show{display:block;animation:panelIn .22s ease}
@keyframes panelIn{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}
.panelbox h3{font-size:12.5px;font-weight:700;margin:0 0 8px}
.panelbox td{padding:3px 12px 3px 0;color:var(--muted)}
.panelbox td b{color:var(--fg)}

@media(max-width:1100px){
  #grid{grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px;padding:16px}
  .bar.collapsible,.view>.bar:not(.collapsible){margin-left:16px;margin-right:16px}
  header .bar{padding:12px 16px}.pagebody{padding:16px}.panelbox{margin-left:16px;margin-right:16px}
}
@media(max-width:720px){
  #sidewrap{width:58px!important;min-width:58px!important;max-width:58px!important}
  .titlesub,#minfo{display:none}
}
/* ---------- gallery heads & compact tiles (both pages show photos) ---------- */
.gallery-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:14px 24px 0;padding:9px 14px;background:var(--panel-2);border:1px solid var(--border-soft);border-radius:var(--r)}
.gallery-head .bar-label{flex:none}
.gallery-head .k{font-size:11.5px}
.gallery-head .grow{margin-left:auto}
.k.tip{color:var(--faint)}
.seg-toggle{display:inline-flex;gap:3px;padding:3px;background:var(--card);border:1px solid var(--border-soft);border-radius:9px}
.seg-toggle button{height:26px;padding:0 12px;border:0;background:transparent;color:var(--muted);font-size:12px;font-weight:600;border-radius:7px}
.seg-toggle button:hover{color:var(--fg);border-color:transparent}
.seg-toggle button.on{background:var(--grad);color:#fff;box-shadow:0 2px 8px rgba(113,137,255,.28)}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(174px,1fr));gap:14px;padding:16px 24px 60px;align-items:start}
.tile{background:var(--card);border:1px solid var(--border-soft);border-radius:12px;overflow:hidden;box-shadow:0 3px 10px rgba(0,0,0,.12);transition:transform .16s,border-color .16s,box-shadow .16s}
.tile:hover{transform:translateY(-2px);border-color:var(--border);box-shadow:var(--shadow)}
.tile .thumb{height:162px;min-height:162px;padding:5px}
.tile .badge{top:7px;left:7px;font-size:10px;padding:2px 7px}
.tile .badge.human{right:7px}
.tmeta{padding:8px 10px 10px;display:flex;flex-direction:column;gap:3px}
.tmeta .name{font-size:10.5px}
.tline{display:flex;gap:6px;align-items:baseline;font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tline b{color:var(--fg);font-size:12px}
.chiprow{display:flex;gap:6px;flex-wrap:wrap;flex-basis:100%;align-items:center}
.fchip{height:24px;padding:0 9px;font-size:11px;border-radius:999px;background:var(--card-hi);border-color:var(--border-soft);color:var(--muted)}
.fchip:hover{color:var(--accent);border-color:var(--accent)}
.fchip.none{border-style:dashed;background:transparent}
.fchip.on{background:var(--grad);color:#fff;border-color:transparent;font-weight:650}
.chipkey{font-weight:700;color:var(--accent);margin-right:5px}
/* ---- inline marking on the tagging-page preview tiles ---- */
.chiprow .grow{margin-left:auto}
.tile.s-pass{border-color:rgba(61,219,150,.5)}
.tile.s-reject{border-color:rgba(243,119,139,.5)}
.tile .acts{display:flex;gap:4px;padding:7px 8px;border-top:1px solid var(--border-soft);background:rgba(0,0,0,.07)}
body.light .tile .acts{background:rgba(30,50,90,.025)}
.tile .acts button{flex:1;min-width:0;height:26px;padding:0 2px;font-size:10.5px;font-weight:600;border-radius:7px}
.tile .racts{display:flex;gap:3px;align-items:center;padding:6px 8px;border-top:1px solid var(--border-soft)}
.tile .racts .k{font-size:10px;flex:none}
.tile .racts button{flex:1;min-width:0;height:24px;padding:0 1px;font-size:10px;border-radius:6px}
@media(max-width:1100px){.gallery-head{margin-left:16px;margin-right:16px}.gallery{padding:16px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}}

@media(prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}
}
</style>
</head>
<body>
<div id="layout">
<div id="sidewrap">
  <div id="sidedrag" title="拖动调整宽度 / drag to resize"></div>
  <aside id="sidebar">
    <div class="brand">
      <div class="brandlogo"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5v-9Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/></svg></div>
      <div class="brandtext"><b>Curation Studio</b><small>数据集复核工作台</small></div>
    </div>
    <div class="sidehead"><span class="sidetitle" data-i18n="side_title">侧边栏</span><button id="sideicon" data-i18n-title="side_icons" aria-label="Toggle sidebar">»</button></div>
    <div class="navgroup">
      <div class="navitem active" data-view="photo" data-i18n-title="nav_photo"><span class="nico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="m4 17 5-5 3.5 3.5L16 12l4 4"/></svg></span><span class="nlbl" data-i18n="nav_photo">相册管理</span></div>
      <div class="navitem" data-view="tagx" data-i18n-title="nav_tagx"><span class="nico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11V5a2 2 0 0 1 2-2h6l9 9-8 8-9-9Z"/><circle cx="7.5" cy="7.5" r="1.3"/></svg></span><span class="nlbl" data-i18n="nav_tagx">打标导出</span></div>
      <div class="navitem" data-view="hist" data-i18n-title="nav_hist"><span class="nico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.6 2.1"/></svg></span><span class="nlbl" data-i18n="nav_hist">历史管理</span></div>
      <div class="navitem" data-view="audit" data-i18n-title="nav_audit"><span class="nico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="3" width="14" height="18" rx="2.5"/><path d="M9 8h6M9 12h6M9 16h4"/></svg></span><span class="nlbl" data-i18n="nav_audit">审计日志</span></div>
    </div>
    <div class="sidefoot"><span class="livedot"></span><div><b>LOCAL WORKBENCH</b><small>Offline · Private</small></div></div>
  </aside>
</div>
<div id="maincol">
<header>
  <div class="bar">
    <div class="titlewrap"><h1 id="viewtitle" data-i18n="nav_photo">相册管理</h1><span class="titlesub">Curation Studio</span></div>
    <span class="pill" id="dbstat"></span>
    <span style="margin-left:auto"></span>
    <select id="gpumode" data-i18n-title="gpu_mode_title">
      <option value="auto" data-i18n="gpu_mode_auto">自动模式</option>
      <option value="cpu" data-i18n="gpu_mode_cpu">CPU 模式</option>
      <option value="gpu" data-i18n="gpu_mode_gpu">GPU 模式</option>
    </select>
    <select id="langsel" title="Language / 语言"><option value="zh">中文</option><option value="en">English</option></select>
    <button id="themetoggle" class="iconbtn" title="切换浅色 / Light mode"><span id="themeicon">☾</span></button>
    <input type="file" id="file" accept=".csv">
    <span id="drop" data-i18n="drop">拖拽 CSV</span>
    <select id="servercsvs"><option value="" data-i18n="load_csv">导入服务器 CSV…</option></select>
    <span class="bar-sep"></span>
    <button id="tidy" data-i18n-title="tidy_title" data-i18n="tidy">隐藏工具栏</button>
  </div>
</header>
<div id="view-photo" class="view active">
  <div class="bar collapsible">
    <span class="bar-label" data-i18n="filter_label">筛选</span>
    <input type="text" id="q" data-i18n-ph="search">
    <select id="ast" data-i18n-title="ast_title">
      <option value="" data-i18n="ast_all">全部自动判定</option>
      <option value="auto_accept" data-i18n="ast_auto_accept">自动：通过</option>
      <option value="review" data-i18n="ast_review">自动：待复核</option>
      <option value="reject" data-i18n="ast_reject">自动：剔除</option>
    </select>
    <select id="hst" data-i18n-title="hst_title">
      <option value="" data-i18n="hst_all">全部人工状态</option>
      <option value="__none" data-i18n="hst_none">人工：未复核</option>
      <option value="pass" data-i18n="hst_pass">人工：通过</option>
      <option value="review" data-i18n="hst_review">人工：待定</option>
      <option value="reject" data-i18n="hst_reject">人工：剔除</option>
    </select>
    <select id="rst" data-i18n-title="rst_title">
      <option value="" data-i18n="rst_all">全部分级</option>
      <option value="rating:s" data-i18n="rst_s">分级 s（安全）</option>
      <option value="rating:q" data-i18n="rst_q">分级 q（存疑）</option>
      <option value="rating:e" data-i18n="rst_e">分级 e（露骨）</option>
      <option value="__none" data-i18n="rst_none">无分级</option>
    </select>
    <select id="jst" data-i18n-title="jst_title">
      <option value="" data-i18n="jst_all">全部分级判定</option>
      <option value="ok" data-i18n="jst_ok">分级合理</option>
      <option value="warn" data-i18n="jst_warn">需留意</option>
      <option value="bad" data-i18n="jst_bad">边界/冲突</option>
      <option value="none" data-i18n="jst_none">无分数</option>
    </select>
    <select id="aist" data-i18n-title="aist_title">
      <option value="" data-i18n="aist_all">全部 AI 信号</option>
      <option value="high_ai" data-i18n="aist_high_ai">高置信 AI 生成</option>
      <option value="likely_ai" data-i18n="aist_likely_ai">疑似 AI 生成</option>
      <option value="ai_assisted" data-i18n="aist_ai_assisted">疑似 AI 辅助</option>
      <option value="none" data-i18n="aist_none">无 AI 信号</option>
    </select>
    <select id="arc" data-i18n-title="arc_title">
      <option value="" data-i18n="arc_all">全部归档状态</option>
      <option value="unarchived" data-i18n="arc_unarchived">未归档</option>
      <option value="archived" data-i18n="arc_archived">已归档</option>
    </select>
    <input type="number" id="tcmin" min="0" style="width:92px" data-i18n-ph="tc_ph" data-i18n-title="tc_title">
    <input type="number" id="tcmax" min="0" style="width:64px" data-i18n-title="tcmax_title">
    <input type="text" inputmode="numeric" maxlength="10" placeholder="YYYY-MM-DD" id="dfrom" style="width:140px" data-i18n-title="dfrom_title">
    <input type="text" inputmode="numeric" maxlength="10" placeholder="YYYY-MM-DD" id="dto" style="width:140px" data-i18n-title="dto_title">
    <button id="wallphoto" class="walltoggle iconbtn" data-i18n-title="wall_title" aria-label="Photo preview"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="m4 17 5-5 3.5 3.5L16 12l4 4"/></svg></button>
    <span class="k" id="photoheadstat"></span>
    <span class="k tip walltip walltip-photo" data-i18n="wall_collapsed">照片预览已收起 · 点图标展开</span>
    <span class="k tip" data-i18n="gx_tip">两页筛选相互独立；本页筛选只作用于相册预览</span>
    <span class="stat" id="stat"></span>
  </div>
  <div id="grid"></div>
</div>
<div id="view-tagx" class="view">
  <div class="bar">
    <span class="bar-label" data-i18n="gx_in">入库 / 打标</span>
    <span class="k"><span data-i18n="raw_before">raw 待处理</span> <b id="rawcount">0</b> <span data-i18n="raw_after">张</span></span>
    <button id="tagraw" class="primary" data-i18n="tagraw">打标 raw 并载入</button>
    <label class="k" id="gpulabel" style="display:none"><input type="checkbox" id="usegpu" checked> <span id="gpuname" data-i18n="gpu_accel">GPU 加速</span></label>
    <span class="k" id="tagstatus"></span>
    <button id="redetect" data-i18n-title="redetect_title" data-i18n="redetect">重检测 GPU</button>
    <span class="bar-sep"></span>
    <button id="impdata" data-i18n="impdata">导入外部数据</button>
    <button id="dspanel" data-i18n="dspanel">批次管理</button>
    <div class="seg-toggle">
      <button id="gxraw" data-i18n="gx_raw">待打标 raw</button>
      <button id="gxexport" data-i18n="gx_export">导出范围预览</button>
    </div>
    <button id="walltagx" class="walltoggle iconbtn" data-i18n-title="wall_title" aria-label="Photo preview"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="m4 17 5-5 3.5 3.5L16 12l4 4"/></svg></button>
    <button id="txadvtoggle" class="advbtn" data-i18n="adv_more" data-i18n-title="adv_title">更多工具</button>
  </div>
  <div class="bar">
    <span class="bar-label" data-i18n="gx_out">出库 / 导出</span>
    <select id="expscope" data-i18n-title="exp_scope_title">
      <option value="filtered" data-i18n="exp_filtered">导出当前筛选</option>
      <option value="all" data-i18n="exp_all">导出全部记录</option>
    </select>
    <button id="export" class="primary" data-i18n="export">导出复核 CSV</button>
    <button id="exportindex" data-i18n="export_index">导出三库索引</button>
    <button id="openfolder" data-i18n="openfolder">打开导出目录</button>
    <span class="k" id="tagxhint"></span>
  </div>
  <div class="bar collapsible" id="tagxfilter">
    <span class="bar-label" data-i18n="filter_label">筛选</span>
    <input type="text" id="txq" data-i18n-ph="gx_search_ph">
    <select id="txhst" data-i18n-title="hst_title">
      <option value="" data-i18n="hst_all">全部人工状态</option>
      <option value="__none" data-i18n="hst_none">人工：未复核</option>
      <option value="pass" data-i18n="hst_pass">人工：通过</option>
      <option value="review" data-i18n="hst_review">人工：待定</option>
      <option value="reject" data-i18n="hst_reject">人工：剔除</option>
    </select>
    <select id="txast" data-i18n-title="ast_title">
      <option value="" data-i18n="ast_all">全部自动判定</option>
      <option value="auto_accept" data-i18n="ast_auto_accept">自动：通过</option>
      <option value="review" data-i18n="ast_review">自动：待复核</option>
      <option value="reject" data-i18n="ast_reject">自动：剔除</option>
    </select>
    <select id="txrst" data-i18n-title="rst_title">
      <option value="" data-i18n="rst_all">全部分级</option>
      <option value="rating:s" data-i18n="rst_s">分级 s（安全）</option>
      <option value="rating:q" data-i18n="rst_q">分级 q（存疑）</option>
      <option value="rating:e" data-i18n="rst_e">分级 e（露骨）</option>
      <option value="__none" data-i18n="rst_none">无分级</option>
    </select>
    <select id="txjst" data-i18n-title="jst_title">
      <option value="" data-i18n="jst_all">全部分级判定</option>
      <option value="ok" data-i18n="jst_ok">分级合理</option>
      <option value="warn" data-i18n="jst_warn">需留意</option>
      <option value="bad" data-i18n="jst_bad">边界/冲突</option>
      <option value="none" data-i18n="jst_none">无分数</option>
    </select>
    <select id="txaist" data-i18n-title="aist_title">
      <option value="" data-i18n="aist_all">全部 AI 信号</option>
      <option value="high_ai" data-i18n="aist_high_ai">高置信 AI 生成</option>
      <option value="likely_ai" data-i18n="aist_likely_ai">疑似 AI 生成</option>
      <option value="ai_assisted" data-i18n="aist_ai_assisted">疑似 AI 辅助</option>
      <option value="none" data-i18n="aist_none">无 AI 信号</option>
    </select>
    <select id="txarc" data-i18n-title="arc_title">
      <option value="" data-i18n="arc_all">全部归档状态</option>
      <option value="unarchived" data-i18n="arc_unarchived">未归档</option>
      <option value="archived" data-i18n="arc_archived">已归档</option>
    </select>
    <select id="txtrd" data-i18n-title="trd_title">
      <option value="" data-i18n="trd_all">全部训练状态</option>
      <option value="untrained" data-i18n="trd_untrained">未训练</option>
      <option value="trained" data-i18n="trd_trained">已训练</option>
    </select>
    <select id="txds" data-i18n-title="ds_title">
      <option value="" data-i18n="ds_all">全部批次</option>
    </select>
    <input type="number" id="txtcmin" min="0" style="width:92px" data-i18n-ph="tc_ph" data-i18n-title="tc_title">
    <input type="number" id="txtcmax" min="0" style="width:64px" data-i18n-title="tcmax_title">
    <input type="text" inputmode="numeric" maxlength="10" placeholder="YYYY-MM-DD" id="txdfrom" style="width:140px" data-i18n-title="dfrom_title">
    <input type="text" inputmode="numeric" maxlength="10" placeholder="YYYY-MM-DD" id="txdto" style="width:140px" data-i18n-title="dto_title">
    <button id="txclear" class="fchip none" data-i18n="gx_clear_filters">清除筛选</button>
    <span class="k tip" data-i18n="gx_filter_hint">本页筛选独立，作用于导出范围与预览</span>
    <span class="k" id="txstat" style="margin-left:auto"></span>
    <span class="k tip walltip walltip-tagx" data-i18n="wall_collapsed">照片预览已收起 · 点图标展开</span>
    <div class="chiprow" id="filterchips"></div>
    <div class="chiprow" id="txquick">
      <span class="k" data-i18n="gx_quick">快捷范围</span>
      <button class="fchip" id="txpending" data-i18n="gx_pending">拉取未打标</button>
      <button class="fchip" id="txreview" data-i18n="gx_quick_review">只看待定</button>
      <button class="fchip" id="txreject" data-i18n="gx_quick_reject">只看剔除</button>
      <span class="k tip" data-i18n="gx_quick_hint">筛选结果可直接打标并导出</span>
    </div>
    <div class="chiprow" id="tagxbulk" style="display:none">
      <span class="k" data-i18n="gx_bulk">批量标记（当前预览）</span>
      <button class="fchip" id="gxbp" data-i18n="card_pass">通过</button>
      <button class="fchip" id="gxbr" data-i18n="card_maybe">待定</button>
      <button class="fchip" id="gxbx" data-i18n="card_reject">淘汰</button>
      <button class="fchip" id="gxbc" data-i18n="gx_bulk_clear">清除人工标记</button>
      <span class="grow"></span>
      <span class="k tip" data-i18n="gx_mark_hint">可在本页直接标记，与相册管理实时同步</span>
    </div>
  </div>
  <div class="bar collapsible txadvanced">
    <span class="bar-label" data-i18n="bulk_label">批量</span>
    <span class="k"><span data-i18n="bulk_before">一键操作（仅作用于当前筛选</span> <b id="fcount">0</b> <span data-i18n="bulk_after">条）：</span></span>
    <button id="ba" data-i18n="ba">全部通过 (A)</button>
    <button id="br" data-i18n="br">全部剔除 (D)</button>
    <button id="bclear" data-i18n="bclear">清除人工标记</button>
    <button id="bundo" disabled data-i18n="bundo">撤销上次批量</button>
    <span class="bar-sep"></span>
    <select id="brating" data-i18n-title="brating_title">
      <option value="rating:s" data-i18n="rst_s">分级 s（安全）</option>
      <option value="rating:q" data-i18n="rst_q">分级 q（存疑）</option>
      <option value="rating:e" data-i18n="rst_e">分级 e（露骨）</option>
      <option value="" data-i18n="rating_auto">恢复自动</option>
    </select>
    <button id="bsetrating" data-i18n="bsetrating">应用分级</button>
    <span class="k" id="hint"></span>
  </div>
  <div class="bar collapsible txadvanced">
    <span class="bar-label" data-i18n="side_photo">照片管理</span>
    <span class="k" data-i18n="archive_label">归档：</span>
    <select id="archscope" data-i18n-title="arch_scope_title">
      <option value="all" data-i18n="arch_all">全部记录</option>
      <option value="filtered" data-i18n="arch_filtered">当前筛选</option>
    </select>
    <select id="ttime" data-i18n-title="ttime_title">
      <option value="date" data-i18n="ttime_date">时间=日期</option>
      <option value="batch" data-i18n="ttime_batch">时间=批次</option>
    </select>
    <span class="k" data-i18n="seg_label">归档层级：</span>
    <select id="seg1" data-i18n-title="seg_title">
      <option value="time" data-i18n="seg_time">时间</option>
      <option value="character" data-i18n="seg_character">角色</option>
      <option value="grade" data-i18n="seg_grade">人工判定</option>
      <option value="rating" data-i18n="seg_rating">分级 s/q/e</option>
      <option value="auto" data-i18n="seg_auto">自动判定</option>
      <option value="ai" data-i18n="seg_ai">AI 生成</option>
      <option value="" data-i18n="seg_none">无</option>
    </select>
    <select id="seg2" data-i18n-title="seg_title">
      <option value="time" data-i18n="seg_time">时间</option>
      <option value="character" selected data-i18n="seg_character">角色</option>
      <option value="grade" data-i18n="seg_grade">人工判定</option>
      <option value="rating" data-i18n="seg_rating">分级 s/q/e</option>
      <option value="auto" data-i18n="seg_auto">自动判定</option>
      <option value="ai" data-i18n="seg_ai">AI 生成</option>
      <option value="" data-i18n="seg_none">无</option>
    </select>
    <select id="seg3" data-i18n-title="seg_title">
      <option value="time" data-i18n="seg_time">时间</option>
      <option value="character" data-i18n="seg_character">角色</option>
      <option value="grade" selected data-i18n="seg_grade">人工判定</option>
      <option value="rating" data-i18n="seg_rating">分级 s/q/e</option>
      <option value="auto" data-i18n="seg_auto">自动判定</option>
      <option value="ai" data-i18n="seg_ai">AI 生成</option>
      <option value="" data-i18n="seg_none">无</option>
    </select>
    <select id="seg4" data-i18n-title="seg_title">
      <option value="time" data-i18n="seg_time">时间</option>
      <option value="character" data-i18n="seg_character">角色</option>
      <option value="grade" data-i18n="seg_grade">人工判定</option>
      <option value="rating" data-i18n="seg_rating">分级 s/q/e</option>
      <option value="auto" data-i18n="seg_auto">自动判定</option>
      <option value="ai" data-i18n="seg_ai">AI 生成</option>
      <option value="" selected data-i18n="seg_none">无</option>
    </select>
    <label class="k"><input type="checkbox" id="incun"> <span data-i18n="incun">含未复核</span></label>
    <button id="prevarch" data-i18n="prevarch">预览归档</button>
    <button id="doarch" class="primary" data-i18n="doarch">执行归档</button>
    <button id="undarch" disabled data-i18n="undarch">撤销上次归档</button>
    <button id="openarch" data-i18n="openarch">打开归档目录</button>
  </div>
  <div id="archpanel" class="panelbox"></div>
  <div id="tagxpanel" class="panelbox"></div>
  <div id="tagxgrid" class="gallery"></div>
</div>
<div id="view-hist" class="view">
  <div class="bar">
    <button id="exphist" data-i18n="refresh">刷新</button>
    <button id="openfolder2" data-i18n="openfolder">打开导出目录</button>
    <span class="k" id="histstat"></span>
  </div>
  <div id="histbody" class="pagebody"></div>
</div>
<div id="view-audit" class="view">
  <div class="bar">
    <button id="auditbtn" data-i18n="refresh">刷新</button>
    <span class="k" id="auditstat"></span>
  </div>
  <div id="auditbody" class="pagebody"></div>
</div>
</div>
</div>
<div id="modal"><button id="close" data-i18n="close">关闭 (Esc)</button><div id="mcontent"><div id="mimgbox"><img id="mimg"></div><div id="minfo"><div id="mscroll"></div><div id="mfoot"></div></div></div></div>
<script>
window.__INIT_LANG__="%%INIT_LANG%%";
let rows=[], cols=[], shown=[], tagxShown=[], modalList=[], modalIdx=-1, undoStack=[], dbSummaryData={}, lastStateBatch='', modalCanMark=false;
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* DOM-based image fallback: inline HTML inside an onerror attribute breaks on nested quotes */
function imgError(el){
  el.style.display='none';
  const s=document.createElement('span'); s.className='k'; s.textContent=t('img_missing');
  el.parentNode.appendChild(s);
}
let LANG=window.__INIT_LANG__||'zh';
try{const saved=localStorage.getItem('tagger_lang');if(saved==='zh'||saved==='en')LANG=saved;}catch(e){}
const I18N={
  zh:{
    title:'二次元数据集人工复核台', dbstat:'数据库 <b>{total}</b> 张 · 未归档 <b>{unarchived}</b> · 未人工复核 <b>{human_none}</b>',
    filter_label:'筛选', bulk_label:'批量', flow_label:'流程',
    arc_title:'按归档状态筛选', arc_all:'全部归档状态', arc_unarchived:'未归档', arc_archived:'已归档',
    trd_title:'按训练状态筛选', trd_all:'全部训练状态', trd_untrained:'未训练', trd_trained:'已训练',
    ds_title:'按数据批次筛选', ds_all:'全部批次',
    impdata:'导入外部数据', dspanel:'批次管理',
    imp_h3:'导入外部数据（图片复制进 data\\library\\<批次名>，不改动原文件）',
    imp_src:'图片来源文件夹', imp_csv:'打标 CSV（可选）', imp_csv_ph:'留空则只导入图片，稍后打标',
    imp_copy:'复制进库', imp_name:'批次名', imp_scan:'扫描预览', imp_apply:'确认导入',
    imp_stat_scan:'扫描中…', imp_stat_run:'导入中…',
    imp_preview:'图片 {n} 张 · 库内 CSV {c} 个 · 格式 {fmt}',
    imp_done:'导入完成：图片 {images} 张（复制 {copied}）· 入库 {rows} 条（带标签 {with_tags}）· 位置 {library}',
    imp_bad_src:'请先填写图片来源文件夹', imp_bad_name:'批次名只能包含中英文、数字、空格与 - _ . ( ) [ ] { }',
    ds_h3:'数据批次管理（「已训练」的批次可在筛选中剔除，不影响训练流水线取数）',
    ds_col_name:'批次', ds_col_source:'来源', ds_col_images:'图片', ds_col_trained:'已训练',
    ds_col_status:'训练状态', ds_col_note:'备注', ds_col_acts:'操作',
    ds_mark:'标记已训练', ds_unmark:'撤销标记', ds_delete:'删除记录',
    ds_export:'合并导出勾选批次（含 own）', ds_delete_confirm:'确定删除批次「{name}」的数据库记录？\n磁盘图片与打标 CSV 都保留，仅移除库内该批记录，不可撤销。',
    ds_mark_done:'已把批次「{name}」标记为已训练（{n} 条）', ds_unmark_done:'已撤销批次「{name}」的训练标记（{n} 条）',
    ds_del_done:'已删除批次「{name}」的 {n} 条记录（图片保留）',
    ds_export_done:'合并导出完成（{n} 条）：{path}',
    ds_own_protect:'own 批次是本地原始数据：可标记已训练/撤销，但不能删除',
    export_index:'导出三库索引', index_exported:'三库索引已导出（{scope}，基于 {n} 张图片）：角色 {c} / 风格 {s} / 姿势 {p} 个标签',
    hint_db_loaded:'已从数据库载入 {n} 条（未人工复核优先）', hint_csv_imported:'已导入 CSV 到数据库：{name}，共 {n} 条',
    drop:'拖拽 CSV', load_csv:'导入服务器 CSV…', search:'搜索文件名 / 角色 / 标签',
    ast_title:'按自动打标状态筛选', ast_all:'全部自动判定', ast_auto_accept:'自动：通过', ast_review:'自动：待复核', ast_reject:'自动：剔除',
    hst_title:'按人工复核状态筛选', hst_all:'全部人工状态', hst_none:'人工：未复核', hst_pass:'人工：通过', hst_review:'人工：待定', hst_reject:'人工：剔除',
    rst_title:'按分级筛选（含人工修正）', rst_all:'全部分级', rst_s:'分级 s（安全）', rst_q:'分级 q（存疑）', rst_e:'分级 e（露骨）', rating_auto:'恢复自动',
    manual_rating_title:'人工修正分级（覆盖自动分级，用于筛选、合理性参考与归档）', card_manual_rating:'人工分级', rating_reset_title:'恢复自动分级',
    brating_title:'批量设置人工分级（仅作用于当前筛选）', bsetrating:'应用分级',
    jst_title:'按分级合理性筛选', jst_all:'全部分级判定', jst_ok:'分级合理', jst_warn:'需留意', jst_bad:'边界/冲突', jst_none:'无分数',
    aist_title:'按 AI 生成信号筛选（Danbooru meta 头弱信号）', aist_all:'全部 AI 信号', aist_high_ai:'高置信 AI 生成', aist_likely_ai:'疑似 AI 生成', aist_ai_assisted:'疑似 AI 辅助', aist_none:'无 AI 信号',
    export:'导出复核 CSV', exp_scope_title:'选择导出范围', exp_filtered:'导出当前筛选', exp_all:'导出全部记录', openfolder:'打开导出目录', bulk_before:'一键操作（仅作用于当前筛选', bulk_after:'条）：',
    ba:'全部通过 (A)', br:'全部剔除 (D)', bclear:'清除人工标记', bundo:'撤销上次批量',
    raw_before:'raw 待处理', raw_after:'张', tagraw:'打标 raw 并载入', gpu_accel:'GPU 加速', redetect_title:'重新检测 AMD ROCm / NVIDIA CUDA；也可在 gpu_python.txt 指定 Python 路径', redetect:'重检测 GPU',
    archive_label:'归档：', arch_scope_title:'归档范围', arch_all:'全部记录', arch_filtered:'当前筛选', ttime_title:'时间目录格式', ttime_date:'时间=日期', ttime_batch:'时间=批次', char_sep:'/ 角色 /',
    ggroup_title:'第三层目录（分组）', ggroup_human:'分组=人工判定', ggroup_rating:'分组=分级 s/q/e', ggroup_auto:'分组=自动判定',
    incun:'含未复核', splitai_title:'归档层级顺序（旧版固定为 时间→角色→分组[→AI]）', splitai:'区分 AI 生成',
    seg_label:'归档层级：', seg_title:'归档目录层级，可自选顺序与组合', seg_none:'无', seg_time:'时间', seg_character:'角色', seg_grade:'人工判定', seg_rating:'分级 s/q/e', seg_auto:'自动判定', seg_ai:'AI 生成',
    seg_dup:'层级选项重复，已自动忽略',
    rst_none:'无分级', tc_ph:'标签数≥', tc_title:'按 general 标签数量下限筛选', tcmax_title:'标签数上限',
    dfrom_title:'更新日期起（YYYY-MM-DD）', dto_title:'更新日期止（YYYY-MM-DD）',
    bulk_confirm:'确认批量操作：将把当前筛选的 {n} 张图全部标记为「{val}」，可通过「撤销上次批量」恢复。继续？',
    bulk_confirm_rating:'确认批量分级：将把当前筛选的 {n} 张图的人工分级全部设为「{val}」，可通过「撤销上次批量」恢复。继续？',
    bulk_confirm_clear:'确认清除：将清空当前筛选中 {n} 张图的人工状态，可通过「撤销上次批量」恢复。继续？',
    ds_mark_confirm:'确认把批次「{name}」的全部图片标记为{val}？',
    exphist:'导出历史', exphist_h3:'导出历史', exphist_del:'删除记录', exphist_empty:'暂无导出记录',
    exphist_del_confirm:'确认删除这条导出历史记录？（只删记录，不删磁盘上的 CSV 文件）',
    auditbtn:'审计日志', audit_h3:'操作审计日志（最近 300 条）', audit_empty:'暂无审计记录',
    col_time:'时间', col_file:'文件', col_scope:'范围', col_rows:'行数', col_acts:'操作', col_action:'操作', col_detail:'详情',
    tidy:'隐藏工具栏', tidy_show:'显示工具栏', tidy_title:'折叠/展开筛选与批量工具栏，只保留顶部常用按钮',
    adv_more:'更多工具', adv_less:'收起工具', adv_title:'展开/收起批量、归档与进阶工具',
    gx_in:'入库 / 打标', gx_out:'出库 / 导出', gx_gallery:'照片预览', gx_raw:'待打标 raw', gx_export:'导出范围预览',
    gx_raw_hint:'raw 目录等待打标：{n} 张（最多预览 200 张）', gx_export_hint:'即将导出：{n} 张 · {scope}',
    gx_photo_hint:'当前筛选 {n} 张 · 点图片查看大图与详情', gx_gophoto:'去相册管理筛选',
    gx_quick:'快捷范围', gx_pending:'拉取未打标', gx_quick_review:'只看待定', gx_quick_reject:'只看剔除',
    gx_search_ph:'搜索文件名 / 角色 / 标签 / IP / 状态',
    gx_quick_hint:'筛选结果可直接打标并导出', gx_filter_stat:'符合筛选 {n} / {total} 张',
    gx_scope_all_hint:'当前导出范围：全部记录（筛选不生效）', gx_quick_disabled:'切到「导出当前筛选」后可用',
    wall_title:'展开 / 收起照片预览', wall_collapsed:'照片预览已收起 · 点图标展开',
    gx_empty_raw:'raw 目录暂无待打标图片', gx_empty_export:'当前导出范围没有图片',
    gx_untagged:'未打标', gx_tip:'两页筛选相互独立；本页筛选只作用于相册预览',
    gx_filters:'生效筛选', gx_nofilter:'未设置筛选条件（全部记录）',
    gx_bulk:'批量标记（当前预览）', gx_bulk_clear:'清除人工标记', gx_clear_filters:'清除全部筛选',
    gx_mark_hint:'可在本页直接标记，与相册管理实时同步', gx_filter_hint:'本页筛选独立，作用于导出范围与预览',
    gx_raw_modal_tip:'raw 图片尚未入库；点「打标 raw 并载入」后，可在导出范围预览里标记',
    nav_photo:'相册管理', nav_tagx:'打标导出', nav_hist:'历史管理', nav_audit:'审计日志',
    side_title:'导航', side_icons:'切换 详细/仅图标 模式', refresh:'刷新', hist_count:'共 {n} 条',
    side_title:'侧边栏', side_tag:'打标', side_photo:'归档管理', side_exphist:'导出历史', side_audit:'审计日志',
    side_hide_title:'收起侧边栏', side_show_title:'展开侧边栏',
    exp_confirm:'确认导出 CSV：范围「{scope}」，共 {n} 条记录（会写入导出历史）。继续？',
    exp_confirm_idx:'确认导出三库索引（角色/风格/姿势标签频次 CSV）：范围「{scope}」，基于 {n} 张图片统计。导出的是标签种类与出现次数，不是图片明细。继续？',
    exp_confirm_merged:'确认合并导出 {n} 个批次（{names}）为 CSV？',
    prevarch:'预览归档', doarch:'执行归档', undarch:'撤销上次归档', openarch:'打开归档目录', close:'关闭 (Esc)',
    auto_badge_title:'自动打标判定', human_badge_title:'人工复核判定', ai_meta_title:'Danbooru meta 头弱信号：ai-generated / ai-assisted / photo_(medium)',
    shortcut_a:'快捷键 A', shortcut_s:'快捷键 S', shortcut_d:'快捷键 D',
    card_pass:'通过', card_maybe:'待定', card_reject:'剔除', card_char:'角色', card_rating:'分级', card_ip:'IP',
    card_ai:'AI 生成', card_assist:'辅助', card_photo:'照片', empty_filter:'没有符合条件的图片（可调整上方筛选条件）', img_missing:'图片缺失',
    stat:'总 <b>{total}</b> · 自动(通过 <b>{aok}</b>/待复核 <b>{arev}</b>/剔除 <b>{arej}</b>) · 人工(通过 <b>{hok}</b>/待定 <b>{hrev}</b>/剔除 <b>{hrej}</b>/未复核 <b>{hnone}</b>) · 分级(合理 <b>{jok}</b>/留意 <b>{jwarn}</b>/边界冲突 <b>{jbad}</b>/人工修正 <b>{hr}</b>) · AI(高 <b>{aih}</b>/疑 <b>{ail}</b>/辅助 <b>{aia}</b>) · 显示 <b>{shown}</b>',
    hint_imported:'已导入 {name}，共 {n} 条', hint_resolved:'已按归档日志修正 {n} 条图片路径（显示用，导出 CSV 可保存）', hint_marked:'已标记 1 条为{val}', hint_batch:'已一键{val} {n} 条', hint_cleared:'已清除 {n} 条人工标记', hint_undo:'已撤销上次批量操作（{n} 条）',
    hint_rating:'已将 1 条人工分级设为 {val}', hint_rating_reset:'已恢复 1 条自动分级',
    hint_batch_rating:'已批量设置 {n} 条分级为 {val}', hint_batch_rating_reset:'已恢复 {n} 条自动分级',
    csv_no_file:'CSV 缺少 file 列', csv_read_fail:'读取失败',
    rating_none_badge:'无分数', rating_none_msg:'未取得分级分数', rating_ok_badge:'合理', rating_ok_msg:'{top} 领先 {second} {margin}，与标签一致',
    rating_low_badge:'低置信', rating_low_msg:'最高分 {top} 低于共识阈值 {th}',
    rating_boundary_badge:'边界存疑', rating_boundary_msg:'{top}/{second} 仅差 {margin}，需看原图',
    rating_conflict_badge:'与标签冲突', rating_conflict_msg:'判 {top} 但有露骨标签：{tags}',
    rating_noe_badge:'缺少 e 标签', rating_noe_msg:'判 e 但未见确定性器官/性行为标签，可能误升档',
    rating_near_badge:'接近边界', rating_near_msg:'{top} 领先 {second} {margin}，建议扫一眼',
    modal_confidence:'置信度明细', modal_rating_sanity:'分级合理性', modal_rating_override:'人工修正分级', modal_lead:'领先差值', modal_consensus:'共识阈值',
    modal_e_tags:'露骨标签(e)', modal_q_tags:'参考标签(q)', modal_none:'无', modal_ai_signal:'AI 生成信号（弱参考）',
    modal_ai_note:'（≥0.80 高置信 / ≥0.50 疑似，非鉴伪结论）', modal_pass:'通过 (A)', modal_maybe:'待定 (S)', modal_reject:'剔除 (D)', modal_prev:'← 上一张', modal_next:'下一张 →',
    export_ok:'已导出 {n} 条到：{path}', export_fail:'导出失败：{err}',
    arch_preview_h3:'归档预览（{path}）：将移动 <b>{n}</b> 张{skip}', arch_preview_path:'时间 → 角色 → 分组', arch_preview_ai:' → AI 归属',
    arch_preview_skip:'，另有 {n} 张未复核不移动', arch_preview_archskip:'，另有 {n} 张已归档跳过', arch_preview_noun:' 张', arch_preview_empty:'没有可归档的图片',
    arch_no_items:'没有可归档的图片', arch_confirm:'将移动 {n} 张照片到归档目录，继续？', arch_fail:'归档失败：{err}',
    arch_done:'已归档 {n} 张{fail}', arch_fail_n:'，失败 {n} 张', arch_undo_done:'已撤销归档 {n} 张{fail}', arch_undo_fail:'撤销失败：{err}',
    arch_csv_saved:'CSV 已同步更新：{name}', arch_csv_fail:'（CSV 自动同步失败：{err}，请手动导出复核 CSV）',
    tag_starting:'正在启动打标…', tag_failed:'打标失败：{err}', tag_done:'打标完成：{name}', tag_start_fail:'启动打标失败：{err}',
    detect_gpu:'正在检测 GPU…', detect_done:'GPU 检测完成', detect_fail:'检测失败：{err}', gpu_accel_rocm:'ROCm GPU 加速', gpu_accel_cuda:'CUDA GPU 加速',
    gpu_mode_title:'选择运行模式：自动 / CPU / GPU', gpu_mode_auto:'自动模式', gpu_mode_cpu:'CPU 模式', gpu_mode_gpu:'GPU 模式',
    gpu_dep_missing:'检测到 {vendor} 显卡但缺少 GPU 驱动依赖，可运行 安装GPU依赖.bat 自动下载', gpu_installing:'正在下载并安装 GPU 依赖…', gpu_install_done:'GPU 依赖安装完成，可切到 GPU 模式'
  },
  en:{
    title:'Anime Dataset Review Workbench', dbstat:'DB <b>{total}</b> · unarchived <b>{unarchived}</b> · unreviewed <b>{human_none}</b>',
    filter_label:'Filter', bulk_label:'Bulk', flow_label:'Flow',
    arc_title:'Filter by archive status', arc_all:'All archive states', arc_unarchived:'Unarchived', arc_archived:'Archived',
    trd_title:'Filter by training status', trd_all:'All training states', trd_untrained:'Untrained', trd_trained:'Trained',
    ds_title:'Filter by dataset batch', ds_all:'All batches',
    impdata:'Import external data', dspanel:'Batch manager',
    imp_h3:'Import external data (images are copied into data\\library\\<batch>; originals untouched)',
    imp_src:'Image source folder', imp_csv:'Tagging CSV (optional)', imp_csv_ph:'Leave empty to import images only, tag later',
    imp_copy:'Copy into library', imp_name:'Batch name', imp_scan:'Scan preview', imp_apply:'Import now',
    imp_stat_scan:'Scanning…', imp_stat_run:'Importing…',
    imp_preview:'{n} images · {c} CSV files in folder · format {fmt}',
    imp_done:'Imported: {images} images ({copied} copied) · {rows} rows in DB ({with_tags} with tags) · at {library}',
    imp_bad_src:'Enter the image source folder first', imp_bad_name:'Batch name allows letters, digits, spaces and - _ . ( ) [ ] { }',
    ds_h3:'Dataset batches (marking a batch as "trained" lets filters exclude it, without touching training data)',
    ds_col_name:'Batch', ds_col_source:'Source', ds_col_images:'Images', ds_col_trained:'Trained',
    ds_col_status:'Train status', ds_col_note:'Note', ds_col_acts:'Actions',
    ds_mark:'Mark trained', ds_unmark:'Unmark', ds_delete:'Delete records',
    ds_export:'Export checked batches merged (incl. own)', ds_delete_confirm:'Delete DB records of batch "{name}"?\nImage files and CSVs on disk are kept; only this batch\'s records are removed. Cannot be undone.',
    ds_mark_done:'Batch "{name}" marked as trained ({n} rows)', ds_unmark_done:'Training mark removed from "{name}" ({n} rows)',
    ds_del_done:'Deleted {n} records of batch "{name}" (image files kept)',
    ds_export_done:'Merged export finished ({n} rows): {path}',
    ds_own_protect:'The own batch is original local data: it can be marked trained/untrained, but never deleted',
    export_index:'Export 3-library index', index_exported:'3-library index exported ({scope}, from {n} images): {c} character / {s} style / {p} pose tags',
    hint_db_loaded:'Loaded {n} rows from database (unreviewed first)', hint_csv_imported:'Imported CSV into database: {name}, {n} rows',
    drop:'Drop CSV', load_csv:'Import server CSV…', search:'Search file / character / tags',
    ast_title:'Filter by auto tagging status', ast_all:'All auto decisions', ast_auto_accept:'Auto: pass', ast_review:'Auto: review', ast_reject:'Auto: reject',
    hst_title:'Filter by human review status', hst_all:'All human statuses', hst_none:'Human: unreviewed', hst_pass:'Human: pass', hst_review:'Human: maybe', hst_reject:'Human: reject',
    rst_title:'Filter by rating (including manual override)', rst_all:'All ratings', rst_s:'Rating: s (safe)', rst_q:'Rating: q (questionable)', rst_e:'Rating: e (explicit)', rating_auto:'Restore auto',
    manual_rating_title:'Manual rating override (overrides auto rating; used for filtering, sanity reference and archiving)', card_manual_rating:'Manual rating', rating_reset_title:'Restore auto rating',
    brating_title:'Bulk set manual rating (current filter only)', bsetrating:'Apply rating',
    jst_title:'Filter by rating sanity', jst_all:'All rating verdicts', jst_ok:'OK', jst_warn:'Caution', jst_bad:'Borderline / conflict', jst_none:'No score',
    aist_title:'Filter by AI-generation signal (weak Danbooru meta head)', aist_all:'All AI signals', aist_high_ai:'High-confidence AI', aist_likely_ai:'Likely AI', aist_ai_assisted:'Likely AI-assisted', aist_none:'No AI signal',
    export:'Export reviewed CSV', exp_scope_title:'Export scope', exp_filtered:'Current filter only', exp_all:'All rows', openfolder:'Open export folder', bulk_before:'Bulk actions (current filter only:', bulk_after:'items):',
    ba:'Pass all (A)', br:'Reject all (D)', bclear:'Clear human marks', bundo:'Undo last bulk',
    raw_before:'raw pending', raw_after:'images', tagraw:'Tag raw & load', gpu_accel:'GPU acceleration', redetect_title:'Redetect AMD ROCm / NVIDIA CUDA; you can also set Python path in gpu_python.txt', redetect:'Redetect GPU',
    archive_label:'Archive:', arch_scope_title:'Archive scope', arch_all:'All rows', arch_filtered:'Current filter only', ttime_title:'Time directory format', ttime_date:'Time=date', ttime_batch:'Time=batch', char_sep:'/ Character /',
    ggroup_title:'Third-level directory (group)', ggroup_human:'Group=human decision', ggroup_rating:'Group=rating s/q/e', ggroup_auto:'Group=auto decision',
    incun:'Include unreviewed', splitai_title:'Archive level order (legacy fixed layout: time→character→group[→AI])', splitai:'Split by AI generation',
    seg_label:'Archive levels:', seg_title:'Archive directory levels, order and mix freely', seg_none:'None', seg_time:'Time', seg_character:'Character', seg_grade:'Human decision', seg_rating:'Rating s/q/e', seg_auto:'Auto decision', seg_ai:'AI generation',
    seg_dup:'Duplicate level options are ignored',
    rst_none:'No rating', tc_ph:'tags ≥', tc_title:'Filter by minimum general tag count', tcmax_title:'Max tag count',
    dfrom_title:'Updated from date (YYYY-MM-DD)', dto_title:'Updated to date (YYYY-MM-DD)',
    bulk_confirm:'Confirm bulk action: mark ALL {n} images in the current filter as "{val}". You can undo via Undo last bulk. Continue?',
    bulk_confirm_rating:'Confirm bulk rating: set the human rating of ALL {n} images in the current filter to "{val}". You can undo via Undo last bulk. Continue?',
    bulk_confirm_clear:'Confirm clear: remove the human status of {n} images in the current filter. You can undo via Undo last bulk. Continue?',
    ds_mark_confirm:'Mark every image of batch "{name}" as {val}?',
    exphist:'Export history', exphist_h3:'Export history', exphist_del:'Delete record', exphist_empty:'No export records yet',
    exphist_del_confirm:'Delete this export history record? (only the record is removed; the CSV file stays on disk)',
    auditbtn:'Audit log', audit_h3:'Audit log (last 300)', audit_empty:'No audit entries yet',
    col_time:'Time', col_file:'File', col_scope:'Scope', col_rows:'Rows', col_acts:'Actions', col_action:'Action', col_detail:'Detail',
    tidy:'Hide toolbars', tidy_show:'Show toolbars', tidy_title:'Collapse/expand the filter and bulk toolbars, keeping only the top bar',
    adv_more:'More tools', adv_less:'Hide tools', adv_title:'Expand/collapse bulk, archive and advanced tools',
    gx_in:'Ingest / Tagging', gx_out:'Output / Export', gx_gallery:'Photo preview', gx_raw:'Raw queue', gx_export:'Export scope',
    gx_raw_hint:'{n} raw images waiting for tagging (preview capped at 200)', gx_export_hint:'Ready to export: {n} · {scope}',
    gx_photo_hint:'{n} in current filter · click a photo for a larger view', gx_gophoto:'Filter in Photo management',
    gx_quick:'Quick scope', gx_pending:'Pull untagged', gx_quick_review:'Only maybe', gx_quick_reject:'Only rejected',
    gx_search_ph:'Search file / character / tags / IP / status',
    gx_quick_hint:'Mark or export the filtered photos right here', gx_filter_stat:'{n} / {total} match the filters',
    gx_scope_all_hint:'Export scope: all records (filters inactive)', gx_quick_disabled:'Switch to "Current filter only" to use',
    wall_title:'Expand / collapse photo preview', wall_collapsed:'Preview collapsed · click the icon to expand',
    gx_empty_raw:'No images waiting in the raw folder', gx_empty_export:'No images in the current export scope',
    gx_untagged:'Untagged', gx_tip:'Filters are independent per page; these only affect the photo gallery',
    gx_filters:'Active filters', gx_nofilter:'No active filters (all records)',
    gx_bulk:'Bulk mark (current preview)', gx_bulk_clear:'Clear manual marks', gx_clear_filters:'Clear all filters',
    gx_mark_hint:'Mark here directly; changes sync with Photo management', gx_filter_hint:'Independent filters for export scope and preview',
    gx_raw_modal_tip:'Raw images are not in the library yet; run "Tag raw & load" to mark them in Export scope',
    nav_photo:'Photo management', nav_tagx:'Tagging & export', nav_hist:'History', nav_audit:'Audit log',
    side_title:'Navigation', side_icons:'Toggle detail / icon-only mode', refresh:'Refresh', hist_count:'{n} records',
    side_title:'Sidebar', side_tag:'Tagging', side_photo:'Archive management', side_exphist:'Export history', side_audit:'Audit log',
    side_hide_title:'Collapse sidebar', side_show_title:'Expand sidebar',
    exp_confirm:'Confirm CSV export: scope "{scope}", {n} rows (a history record will be written). Continue?',
    exp_confirm_idx:'Confirm exporting the 3-library index (character/style/pose tag-frequency CSVs): scope "{scope}", computed from {n} images. Output is tag counts, not image rows. Continue?',
    exp_confirm_merged:'Confirm merging {n} batches ({names}) into one CSV?',
    prevarch:'Preview archive', doarch:'Run archive', undarch:'Undo last archive', openarch:'Open archive folder', close:'Close (Esc)',
    auto_badge_title:'Auto tagging decision', human_badge_title:'Human review decision', ai_meta_title:'Weak Danbooru meta signal: ai-generated / ai-assisted / photo_(medium)',
    shortcut_a:'Shortcut A', shortcut_s:'Shortcut S', shortcut_d:'Shortcut D',
    card_pass:'Pass', card_maybe:'Maybe', card_reject:'Reject', card_char:'Character', card_rating:'Rating', card_ip:'IP',
    card_ai:'AI gen', card_assist:'Assist', card_photo:'Photo', empty_filter:'No matching images (adjust the filters above)', img_missing:'Image missing',
    stat:'Total <b>{total}</b> · Auto(pass <b>{aok}</b>/review <b>{arev}</b>/reject <b>{arej}</b>) · Human(pass <b>{hok}</b>/maybe <b>{hrev}</b>/reject <b>{hrej}</b>/unreviewed <b>{hnone}</b>) · Rating(OK <b>{jok}</b>/caution <b>{jwarn}</b>/borderline <b>{jbad}</b>/manual <b>{hr}</b>) · AI(high <b>{aih}</b>/likely <b>{ail}</b>/assisted <b>{aia}</b>) · Shown <b>{shown}</b>',
    hint_imported:'Imported {name}, {n} rows', hint_resolved:'Resolved {n} image paths from the archive log (display only; export CSV to save)', hint_marked:'Marked 1 row as {val}', hint_batch:'Bulk marked {n} rows as {val}', hint_cleared:'Cleared {n} human marks', hint_undo:'Undid last bulk action ({n} rows)',
    hint_rating:'Set manual rating for 1 row to {val}', hint_rating_reset:'Restored auto rating for 1 row',
    hint_batch_rating:'Bulk set rating to {val} for {n} rows', hint_batch_rating_reset:'Restored auto rating for {n} rows',
    csv_no_file:'CSV is missing the file column', csv_read_fail:'Read failed',
    rating_none_badge:'No score', rating_none_msg:'No rating scores available', rating_ok_badge:'OK', rating_ok_msg:'{top} leads {second} by {margin}, consistent with tags',
    rating_low_badge:'Low confidence', rating_low_msg:'Top score {top} is below the consensus threshold {th}',
    rating_boundary_badge:'Borderline', rating_boundary_msg:'{top}/{second} differ by only {margin}; inspect the original',
    rating_conflict_badge:'Conflicts with tags', rating_conflict_msg:'Predicted {top} but explicit tags found: {tags}',
    rating_noe_badge:'Missing e tags', rating_noe_msg:'Predicted e but no explicit organ/act tags found; possible false upgrade',
    rating_near_badge:'Near boundary', rating_near_msg:'{top} leads {second} by {margin}; worth a quick glance',
    modal_confidence:'Confidence details', modal_rating_sanity:'Rating sanity', modal_rating_override:'Manual rating override', modal_lead:'Lead margin', modal_consensus:'Consensus threshold',
    modal_e_tags:'Explicit tags (e)', modal_q_tags:'Reference tags (q)', modal_none:'none', modal_ai_signal:'AI-generation signal (weak reference)',
    modal_ai_note:'(>=0.80 high confidence / >=0.50 likely; not a detection verdict)', modal_pass:'Pass (A)', modal_maybe:'Maybe (S)', modal_reject:'Reject (D)', modal_prev:'← Previous', modal_next:'Next →',
    export_ok:'Exported {n} rows to: {path}', export_fail:'Export failed: {err}',
    arch_preview_h3:'Archive preview ({path}): moving <b>{n}</b> images{skip}', arch_preview_path:'Time / Character / Group', arch_preview_ai:' / AI bucket',
    arch_preview_skip:', {n} unreviewed skipped', arch_preview_archskip:', {n} already-archived skipped', arch_preview_noun:' images', arch_preview_empty:'No images to archive',
    arch_no_items:'No images to archive', arch_confirm:'Move {n} images to the archive folder?', arch_fail:'Archive failed: {err}',
    arch_done:'Archived {n} images{fail}', arch_fail_n:', {n} failed', arch_undo_done:'Undid archive for {n} images{fail}', arch_undo_fail:'Undo failed: {err}',
    arch_csv_saved:'CSV synced: {name}', arch_csv_fail:'(CSV auto-sync failed: {err}; please export reviewed CSV manually)',
    tag_starting:'Starting tagging…', tag_failed:'Tagging failed: {err}', tag_done:'Tagging done: {name}', tag_start_fail:'Failed to start tagging: {err}',
    detect_gpu:'Detecting GPU…', detect_done:'GPU detection done', detect_fail:'Detection failed: {err}', gpu_accel_rocm:'ROCm GPU acceleration', gpu_accel_cuda:'CUDA GPU acceleration',
    gpu_mode_title:'Choose run mode: Auto / CPU / GPU', gpu_mode_auto:'Auto mode', gpu_mode_cpu:'CPU mode', gpu_mode_gpu:'GPU mode',
    gpu_dep_missing:'{vendor} GPU detected but driver dependencies are missing; run install_gpu_deps.bat to download them', gpu_installing:'Downloading and installing GPU dependencies…', gpu_install_done:'GPU dependencies installed; you can switch to GPU mode'
  }
};
function t(k,v){let s=(I18N[LANG]&&I18N[LANG][k])||I18N.zh[k]||k;if(v)Object.keys(v).forEach(x=>s=s.replace('{'+x+'}',v[x]));return s;}
function applyI18n(){
  document.documentElement.lang=LANG==='zh'?'zh-CN':'en';
  document.querySelectorAll('[data-i18n]').forEach(el=>el.textContent=t(el.dataset.i18n));
  document.querySelectorAll('[data-i18n-title]').forEach(el=>el.title=t(el.dataset.i18nTitle));
  document.querySelectorAll('[data-i18n-ph]').forEach(el=>el.placeholder=t(el.dataset.i18nPh));
  $('langsel').value=LANG;
  if(dbSummaryData.total!==undefined)updateDBStat(dbSummaryData);
}
const AUTO_KEY={auto_accept:'ast_auto_accept',review:'ast_review',reject:'ast_reject',pass:'hst_pass'};
const HUMAN_KEY={pass:'hst_pass',review:'hst_review',reject:'hst_reject'};
const RATING_KEY={'rating:s':'rst_s','rating:q':'rst_q','rating:e':'rst_e'};
const RATING_BTN=[['rating:s','s'],['rating:q','q'],['rating:e','e']];
const AI_KEY={high_ai:'aist_high_ai',likely_ai:'aist_likely_ai',ai_assisted:'aist_ai_assisted',none:'aist_none'};
const E_TAGS=['pussy','penis','anus','vaginal','anal','fellatio','cum','ejaculation','completely_nude','penetration','sex','masturbation','handjob','vaginal_insertion','oral_sex','peeing'];
const Q_TAGS=['micro_bikini','bikini','areola_slip','nipple_slip','shirt_lift','self_wedgie','wedgie','lingerie','babydoll','thong','panties','nipples','open_shirt','skirt_lift'];
const RATING_CONSENSUS=0.41, RATING_MARGIN_HARD=0.10, RATING_MARGIN_SOFT=0.30;
function aiInfo(r){
  let g=+r.ai_generated_score||0, a=+r.ai_assisted_score||0, o=+r.official_art_score||0, p=+r.photo_medium_score||0;
  if(!r.ai_generated_score && !r.ai_assisted_score){
    try{const m=(JSON.parse(r.raw_scores||'{}').meta)||{};
      g=+m['ai-generated']||0; a=+m['ai-assisted']||0; o=+m['official_art']||0; p=+m['photo_(medium)']||0;}catch(e){}
  }
  const sig=r.ai_signal || (g>=0.8?'high_ai':g>=0.5?'likely_ai':(a>=0.5||(a>=0.25&&g>=0.20))?'ai_assisted':'none');
  return {g,a,o,p,sig,cls:sig==='high_ai'?'bad':sig==='likely_ai'||sig==='ai_assisted'?'warn':'ok'};
}
function autoCls(s){return s==='auto_accept'||s==='pass'?'ok':s==='reject'?'reject':'review';}
function humanCls(s){return s==='pass'?'ok':s==='reject'?'reject':'review';}
function ratingInfo(r){
  let d={}; try{d=(JSON.parse(r.raw_scores||'{}').rating)||{};}catch(e){}
  const s=+d['rating:s']||0, q=+d['rating:q']||0, e=+d['rating:e']||0;
  const arr=[['s',s],['q',q],['e',e]].sort((a,b)=>b[1]-a[1]);
  const tags=(r.general_tags||'').split('|').filter(Boolean);
  const eh=tags.filter(t=>E_TAGS.includes(t)), qh=tags.filter(t=>Q_TAGS.includes(t));
  const top=arr[0], second=arr[1], margin=top[1]-second[1];
  const tagSide=eh.length?'e':qh.length?'q':'s', modelSide=top[0];
  const V={top:top[1].toFixed(2),second:second[0],margin:margin.toFixed(2),th:RATING_CONSENSUS,tags:eh.slice(0,3).join(', ')};
  if(!(s||q||e)) return {cls:'none',badge:t('rating_none_badge'),msg:t('rating_none_msg'),s,q,e,arr,eh,qh,margin:0,tagSide,modelSide};
  let cls='ok', badge=t('rating_ok_badge'), msg='';
  if(top[1]<RATING_CONSENSUS){cls='warn';badge=t('rating_low_badge');msg=t('rating_low_msg',V);}
  else if(margin<RATING_MARGIN_HARD){cls='bad';badge=t('rating_boundary_badge');msg=t('rating_boundary_msg',V);}
  else if(tagSide==='e' && modelSide!=='e'){cls='bad';badge=t('rating_conflict_badge');msg=t('rating_conflict_msg',{...V,top:modelSide});}
  else if(modelSide==='e' && !eh.length){cls='warn';badge=t('rating_noe_badge');msg=t('rating_noe_msg');}
  else if(margin<RATING_MARGIN_SOFT){cls='warn';badge=t('rating_near_badge');msg=t('rating_near_msg',{...V,top:modelSide});}
  else msg=t('rating_ok_msg',{...V,top:modelSide});
  return {cls,badge,msg,s,q,e,arr,eh,qh,margin,tagSide,modelSide};
}
function parseCSV(text){
  text=text.replace(/^\uFEFF/,'');
  const out=[]; let row=[], cur='', q=false;
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(q){ if(c==='"'){ if(text[i+1]==='"'){cur+='"';i++;} else q=false; } else cur+=c; }
    else if(c==='"') q=true;
    else if(c===','){row.push(cur);cur='';}
    else if(c==='\r'){ }
    else if(c==='\n'){row.push(cur);out.push(row);row=[];cur='';}
    else cur+=c;
  }
  if(cur||row.length){row.push(cur);out.push(row);}
  const head=out.shift();
  return {cols:head, rows:out.filter(r=>r.length===head.length).map(r=>Object.fromEntries(head.map((h,i)=>[h,r[i]])))};
}
/* Two independent filter states: one for the photo gallery, one for tagging/export. */
const PHOTO_FILTER_CONTROLS=['q','ast','hst','rst','jst','aist','arc','tcmin','tcmax','dfrom','dto'];
const TAGX_FILTER_CONTROLS=['txq','txast','txhst','txrst','txjst','txaist','txarc','txtrd','txds','txtcmin','txtcmax','txdfrom','txdto'];
function dateVal(id){return String($(id).value||'').trim().replace(/\//g,'-');}
function photoFilters(){
  return {q:$('q').value.trim(), ast:$('ast').value, hst:$('hst').value, rst:$('rst').value,
          jst:$('jst').value, aist:$('aist').value, arc:$('arc').value,
          tcmin:$('tcmin').value, tcmax:$('tcmax').value, dfrom:dateVal('dfrom'), dto:dateVal('dto'),
          trd:'', ds:''};
}
function tagxFilters(){
  return {q:$('txq').value.trim(), ast:$('txast').value, hst:$('txhst').value, rst:$('txrst').value,
          jst:$('txjst').value, aist:$('txaist').value, arc:$('txarc').value,
          trd:$('txtrd').value, ds:$('txds').value,
          tcmin:$('txtcmin').value, tcmax:$('txtcmax').value, dfrom:dateVal('txdfrom'), dto:dateVal('txdto')};
}
function sortRows(){
  rows.sort((a,b)=>{
    const ah=a.human_status?1:0, bh=b.human_status?1:0;
    if(ah!==bh)return ah-bh;
    return String(b.updated_at||'').localeCompare(String(a.updated_at||''))||((+b.id||0)-(+a.id||0));
  });
}
function updateDBStat(s){
  if(!s)return;
  dbSummaryData=s;
  $('dbstat').innerHTML=t('dbstat',s);
}
function loadRows(list,clist,summary){
  cols=clist||Object.keys(list[0]||{});
  rows=list.map(r=>{
    const x={...r, human_status:r.human_status||'', human_note:r.human_note||'', human_rating:r.human_rating||''};
    x._auto_rating=x.rating||'';
    if(x.human_rating) x.rating=x.human_rating;
    return x;
  });
  sortRows();
  updateDBStat(summary);
  render();
}
async function refreshFromDB(hint){
  const d=await fetch('/api/images').then(r=>r.json());
  loadRows(d.rows,d.cols,d.summary);
  if(hint)$('hint').textContent=hint;
  return d;
}
async function importCSVToDB(name,text){
  const d=await fetch('/api/import_csv',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name,text:text||''})}).then(r=>r.json());
  if(d.error){alert(d.error);return;}
  await refreshFromDB(t('hint_csv_imported',{name:d.name,n:d.rows}));
}
async function loadServer(name){
  const r=await fetch('/api/csv?name='+encodeURIComponent(name));
  if(!r.ok){alert(t('csv_read_fail'));return;}
  await importCSVToDB(name, await r.text());
}
function filtered(){return filterRows(photoFilters());}
function filterRows(f){
  const q=(f.q||'').toLowerCase();
  return rows.filter(r=>{
    if(f.ast && (r.status||'')!==f.ast) return false;
    if(f.hst==='__none' ? !!r.human_status : (f.hst && r.human_status!==f.hst)) return false;
    if(f.rst==='__none' ? !!r.rating : (f.rst && r.rating!==f.rst)) return false;
    const tc=+r.general_tag_count||0;
    if(f.tcmin!=='' && tc<+f.tcmin) return false;
    if(f.tcmax!=='' && tc>+f.tcmax) return false;
    const ud=String(r.updated_at||'').slice(0,10);
    if(f.dfrom && (!ud||ud<f.dfrom)) return false;
    if(f.dto && (!ud||ud>f.dto)) return false;
    if(f.jst && (r.rating_verdict||ratingInfo(r).cls)!==f.jst) return false;
    if(f.aist && aiInfo(r).sig!==f.aist) return false;
    if(f.arc==='unarchived' && +r.archived) return false;
    if(f.arc==='archived' && !+r.archived) return false;
    if(f.trd==='trained' && !+r.trained) return false;
    if(f.trd==='untrained' && +r.trained) return false;
    if(f.ds && (r.dataset||'own')!==f.ds) return false;
    if(q){
      const hay=(r.file+' '+r.top_character+' '+r.general_tags+' '+r.copyright_tags+' '+r.reasons+' '+r.human_note+' '+(r.status||'')+' '+(r.human_status||'')+' '+(r.rating||'')+' '+(r.archive_group||'')+' '+(r.dataset||'')).toLowerCase();
      if(!hay.includes(q)) return false;
    }
    return true;
  });
}
function statusOf(r){return r.human_status || r.status || '';}
function render(){
  shown=filterRows(photoFilters());
  tagxShown=filterRows(tagxFilters());
  $('txstat').textContent=t('gx_filter_stat',{n:tagxShown.length,total:rows.length})+
    ($('expscope').value==='all'?' · '+t('gx_scope_all_hint'):'');
  renderGalleryHead();
  if(curView==='tagx'&&tagxSrc==='export')renderTagxGrid();
  const a={ok:0,review:0,reject:0}, h={ok:0,review:0,reject:0,none:0}, j={}, ai={};
  rows.forEach(r=>{
    const s=r.status||'';
    if(s==='auto_accept'||s==='pass')a.ok++; else if(s==='reject')a.reject++; else a.review++;
    const hs=r.human_status||'';
    if(hs==='pass')h.ok++; else if(hs==='reject')h.reject++; else if(hs==='review')h.review++; else h.none++;
    const jc=ratingInfo(r).cls; j[jc]=(j[jc]||0)+1;
    const ac=aiInfo(r).sig; ai[ac]=(ai[ac]||0)+1;
  });
  $('stat').innerHTML=t('stat',{total:rows.length,aok:a.ok,arev:a.review,arej:a.reject,hok:h.ok,hrev:h.review,hrej:h.reject,hnone:h.none,jok:j.ok||0,jwarn:j.warn||0,jbad:j.bad||0,hr:rows.filter(r=>r.human_rating).length,aih:ai.high_ai||0,ail:ai.likely_ai||0,aia:ai.ai_assisted||0,shown:shown.length});
  $('fcount').textContent=tagxShown.length;
  const g=$('grid');
  if(!shown.length){g.innerHTML='<div class="empty">'+esc(t('empty_filter'))+'</div>';return;}
  g.innerHTML=shown.map((r,i)=>{
    const st=statusOf(r), cls=st==='auto_accept'||st==='pass'?'ok':st==='reject'?'reject':'review';
    const ac=r.status?`<span class="badge ${autoCls(r.status)}" title="${esc(t('auto_badge_title'))}">${esc(t(AUTO_KEY[r.status]||r.status))}</span>`:'';
    const hc=r.human_status?`<span class="badge human ${humanCls(r.human_status)}" title="${esc(t('human_badge_title'))}">${LANG==='zh'?'人工:':''}${esc(t(HUMAN_KEY[r.human_status]||r.human_status))}</span>`:'';
    const ri=ratingInfo(r), ai=aiInfo(r), src='/img?path='+encodeURIComponent(r.file)+'&thumb=1';
    return `<div class="card s-${cls}" data-i="${i}">
      <div class="thumb" onclick="openModal(${i})"><img loading="lazy" src="${src}" onerror="imgError(this)">${ac}${hc}</div>
      <div class="meta">
        <div class="name" title="${esc(r.file)}">${esc(r.file.split(/[\\/]/).pop())}</div>
        <div class="line"><span class="k">${esc(t('card_char'))}</span><span class="v">${esc(r.top_character||'—')}</span><span class="score">${esc(r.char_score||'')}</span></div>
        <div class="line"><span class="k">${esc(t('card_rating'))}</span><span class="v">${esc(r.rating||'—')}</span><span class="score">${esc(r.rating_score||'')}</span>${r.human_rating?`<span class="judge warn">${esc(t('card_manual_rating'))}</span>`:''}</div>
        <div class="rline">s <b>${ri.s.toFixed(2)}</b> · q <b>${ri.q.toFixed(2)}</b> · e <b>${ri.e.toFixed(2)}</b></div>
        <div class="judge ${ri.cls}" title="${esc(ri.msg)}">${esc(ri.badge)} · ${esc(ri.msg)}</div>
        <div class="rline" title="${esc(t('ai_meta_title'))}">${esc(t('card_ai'))} <b>${ai.g.toFixed(2)}</b> · ${esc(t('card_assist'))} <b>${ai.a.toFixed(2)}</b> · ${esc(t('card_photo'))} <b>${ai.p.toFixed(2)}</b>${ai.sig!=='none'?` <span class="judge ${ai.cls}">${esc(t(AI_KEY[ai.sig]))}</span>`:''}</div>
        <div class="line"><span class="k">${esc(t('card_ip'))}</span><span class="v">${esc((r.copyright_tags||'—').split('|')[0])}</span></div>
        <div class="tags" title="${esc(r.general_tags)}">${esc(r.general_tags||'')}</div>
        ${r.reasons?`<div class="reason">${esc(r.reasons)}</div>`:''}
      </div>
    </div>`;
  }).join('');
}
async function applyState(ids,fields,hint){
  if(!ids.length)return;
  try{
    const d=await fetch('/api/state',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({ids,fields})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    lastStateBatch=d.batch_id; $('bundo').disabled=false;
    const stamp=new Date().toISOString().replace('T',' ').slice(0,23);
    const byId=new Set(ids.map(String));
    rows.forEach(r=>{
      if(!byId.has(String(r.id)))return;
      Object.entries(fields).forEach(([k,v])=>{r[k]=v;});
      if('human_rating' in fields) r.rating=fields.human_rating||r._auto_rating||'';
      r.updated_at=stamp;
    });
    sortRows(); updateDBStat(d.summary);
    $('hint').textContent=hint;
    render();
  }catch(e){alert(String(e));}
}
function batchMark(val){
  const ids=tagxList().map(r=>r.id);
  if(!ids.length)return;
  if(!confirm(t('bulk_confirm',{n:ids.length,val:t(HUMAN_KEY[val]||val)})))return;
  applyState(ids,{human_status:val},t('hint_batch',{val:t(HUMAN_KEY[val]||val),n:ids.length}));
}
function batchRating(val){
  const ids=tagxList().map(r=>r.id);
  if(!ids.length)return;
  const label=val?t(RATING_KEY[val]||val):t('rating_auto');
  if(!confirm(t('bulk_confirm_rating',{n:ids.length,val:label})))return;
  applyState(ids,{human_rating:val},val?t('hint_batch_rating',{val:label,n:ids.length}):t('hint_batch_rating_reset',{n:ids.length}));
}
function batchClear(){
  const hit=tagxList().filter(r=>r.human_status);
  if(!hit.length)return;
  if(!confirm(t('bulk_confirm_clear',{n:hit.length})))return;
  applyState(hit.map(r=>r.id),{human_status:''},t('hint_cleared',{n:hit.length}));
}
async function undo(){
  if(!lastStateBatch)return;
  try{
    const d=await fetch('/api/undo_state',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({batch_id:lastStateBatch})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    lastStateBatch=''; $('bundo').disabled=true;
    await refreshFromDB(t('hint_undo',{n:d.undone}));
  }catch(e){alert(String(e));}
}
function openModal(i,list){
  modalList=(list==='rows'?rows:shown).slice(); modalIdx=i; modalCanMark=false;
  renderModal();
  $('modal').classList.add('show');
}
function renderModal(){
  const r=modalList[modalIdx]; if(!r)return;
  $('mimg').src='/img?path='+encodeURIComponent(r.file);
  const skip=new Set(['raw_scores','file']);
  let html='<h2>'+esc(r.file.split(/[\\/]/).pop())+'</h2><table>';
  cols.forEach(c=>{if(!skip.has(c))html+=`<tr><td>${esc(c)}</td><td>${esc(r[c])}</td></tr>`;});
  html+='</table>';
  try{
    const raw=JSON.parse(r.raw_scores||'{}');
    html+='<h2 style="margin-top:14px">'+esc(t('modal_confidence'))+'</h2>';
    Object.keys(raw).forEach(k=>{
      html+=`<div style="margin-bottom:8px"><b>${esc(k)}</b><br>`+
        Object.entries(raw[k]).map(([t,v])=>`<span style="display:inline-block;margin:1px 3px;color:var(--muted);font-size:11px">${esc(t)} <span style="color:var(--accent)">${Number(v).toFixed(2)}</span></span>`).join('')+'</div>';
    });
  }catch(e){}
  const ri=ratingInfo(r), sum=(ri.s+ri.q+ri.e)||1;
  html+=`<h2 style="margin-top:14px">${esc(t('modal_rating_sanity'))}</h2>
    <div class="rbar"><i style="width:${(ri.s/sum*100).toFixed(1)}%;background:var(--ok)"></i><i style="width:${(ri.q/sum*100).toFixed(1)}%;background:var(--warn)"></i><i style="width:${(ri.e/sum*100).toFixed(1)}%;background:var(--bad)"></i></div>
    <div class="rline">s <b>${ri.s.toFixed(3)}</b> · q <b>${ri.q.toFixed(3)}</b> · e <b>${ri.e.toFixed(3)}</b> · ${esc(t('modal_lead'))} <b>${ri.margin.toFixed(3)}</b> · ${esc(t('modal_consensus'))} <b>${RATING_CONSENSUS}</b></div>
    <div class="judge ${ri.cls}" style="margin:6px 0">${esc(ri.badge)} · ${esc(ri.msg)}</div>
    <div class="rline">${esc(t('modal_e_tags'))}：${esc(ri.eh.join(', ')||t('modal_none'))}<br>${esc(t('modal_q_tags'))}：${esc(ri.qh.slice(0,8).join(', ')||t('modal_none'))}</div>`;
  const ai=aiInfo(r);
  html+=`<h2 style="margin-top:14px">${esc(t('modal_ai_signal'))}</h2>
    <div class="rline">ai-generated <b>${ai.g.toFixed(3)}</b> · ai-assisted <b>${ai.a.toFixed(3)}</b><br>official_art <b>${ai.o.toFixed(3)}</b> · photo_(medium) <b>${ai.p.toFixed(3)}</b></div>
    <div class="judge ${ai.cls}" style="margin:6px 0">${esc(t(AI_KEY[ai.sig]))}${esc(t('modal_ai_note'))}</div>`;
  $('mscroll').innerHTML=html;
  $('mfoot').innerHTML=(modalCanMark?`<div id="mrating" title="${esc(t('manual_rating_title'))}">
    <span class="k">${esc(t('modal_rating_override'))}</span>
    ${RATING_BTN.map(([v,lab])=>`<button class="${r.rating===v?'sel '+lab:''}" onclick="modalRating('${v}')">${lab}</button>`).join('')}
    <button class="${!r.human_rating?'sel':''}" onclick="modalRating('')" title="${esc(t('rating_reset_title'))}">${esc(t('rating_auto'))}</button>
  </div>
  <div id="macts">
    <button class="${r.human_status==='pass'?'sel ok':''}" onclick="modalMark('pass')">${esc(t('modal_pass'))}</button>
    <button class="${r.human_status==='review'?'sel review':''}" onclick="modalMark('review')">${esc(t('modal_maybe'))}</button>
    <button class="${r.human_status==='reject'?'sel reject':''}" onclick="modalMark('reject')">${esc(t('modal_reject'))}</button>
  </div>`:'')+`<div id="mnav">
    <button onclick="modalStep(-1)">${esc(t('modal_prev'))}</button>
    <span class="k" style="align-self:center">${modalIdx+1} / ${modalList.length}</span>
    <button onclick="modalStep(1)">${esc(t('modal_next'))}</button>
  </div>`;
}
function modalMark(val){
  if(!modalCanMark)return;
  const r=modalList[modalIdx]; if(!r)return;
  applyState([r.id],{human_status:val},t('hint_marked',{val:t(HUMAN_KEY[val]||val)}))
    .then(()=>{if($('modal').classList.contains('show'))renderModal();});
  modalStep(1);
}
function modalRating(val){
  if(!modalCanMark)return;
  const r=modalList[modalIdx]; if(!r)return;
  applyState([r.id],{human_rating:val},val?t('hint_rating',{val:t(RATING_KEY[val]||val)}):t('hint_rating_reset'))
    .then(()=>{if($('modal').classList.contains('show'))renderModal();});
  modalStep(1);
}
function modalStep(d){
  const next=modalIdx+d;
  if(next<0||next>=modalList.length){$('modal').classList.remove('show');return;}
  modalIdx=next;
  if(modalList[modalIdx]&&modalList[modalIdx].__raw)renderModalRaw(); else renderModal();
}
function exportCSV(){
  const scope=$('expscope').value, name='reviewed_'+timePart()+'.csv';
  const n=scope==='all'?rows.length:tagxShown.length;
  if(!confirm(t('exp_confirm',{n,scope:scope==='all'?t('exp_all'):t('exp_filtered')})))return;
  fetch('/api/export_csv',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name,scope,ids:scope==='all'?[]:tagxList().map(r=>r.id),filters:tagxFilters()})}).then(r=>r.json())
    .then(d=>{if(d.error)throw new Error(d.error);alert(t('export_ok',{n:d.count,path:d.path}));refreshCSVList();})
    .catch(e=>alert(t('export_fail',{err:e})));
}
function exportIndex(){
  const scope=$('expscope').value, scopeText=scope==='all'?t('exp_all'):t('exp_filtered');
  const n=scope==='all'?rows.length:tagxShown.length;
  if(!confirm(t('exp_confirm_idx',{n,scope:scopeText})))return;
  fetch('/api/export_index',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({scope,ids:scope==='all'?[]:tagxList().map(r=>r.id),filters:tagxFilters()})}).then(r=>r.json())
    .then(d=>{if(d.error)throw new Error(d.error);alert(t('index_exported',{c:d.counts.character,s:d.counts.style,p:d.counts.pose,n:d.base_rows,scope:d.scope==='all'?t('exp_all'):t('exp_filtered')}));})
    .catch(e=>alert(t('export_fail',{err:e})));
}
let lastBatchId='', pollTimer=null;
function sanitizePart(s){
  s=String(s||'').trim().replace(/[\\/:*?"<>|]/g,'_').replace(/\s+/g,'_').replace(/^\.+|\.+$/g,'').slice(0,80);
  return s||'unknown';
}
function timePart(){
  const d=new Date(), p=n=>String(n).padStart(2,'0');
  return $('ttime').value==='date'
    ? `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}`
    : `${d.getFullYear()}${p(d.getMonth()+1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}`;
}
function groupPart(r){
  return ({pass:'通过',review:'待定',reject:'剔除'}[r.human_status]||'未复核');
}
function aiPart(r){
  const sig=aiInfo(r).sig;
  return ({high_ai:'AI生成_高置信',likely_ai:'AI生成_疑似',ai_assisted:'AI辅助',none:'非AI_无信号'}[sig]||'非AI_无信号');
}
function archiveSegs(){
  const seen=new Set(), segs=[];
  ['seg1','seg2','seg3','seg4'].forEach(id=>{
    const v=$(id).value;
    if(v && !seen.has(v)){seen.add(v);segs.push(v);}
  });
  return segs;
}
function segPart(r,s){
  if(s==='time') return timePart();
  if(s==='character') return sanitizePart(r.top_character||'unknown');
  if(s==='grade') return sanitizePart(groupPart(r));
  if(s==='rating') return sanitizePart(({'rating:s':'s_safe','rating:q':'q_questionable','rating:e':'e_explicit'}[r.rating]||'无分级'));
  if(s==='auto') return sanitizePart(({auto_accept:'自动通过',review:'自动待复核',reject:'自动剔除',pass:'通过'}[r.status]||'未知'));
  if(s==='ai') return sanitizePart(aiPart(r));
  return 'unknown';
}
function archivePlan(){
  const inc=$('incun').checked, segs=archiveSegs(), plan=[], skip=[], archSkip=[];
  const scopeRows=$('archscope').value==='filtered'?tagxShown:rows;
  scopeRows.forEach(r=>{
    if(+r.archived){archSkip.push(r);return;}
    if(!inc && !r.human_status){skip.push(r);return;}
    const old=r.file;
    const parts=segs.map(s=>segPart(r,s));
    parts.push(old.split(/[\\/]/).pop());
    plan.push({r, file:old, dest:parts.join('/')});
  });
  return {plan, skip, segs, archSkip};
}
function showArchivePreview(){
  const {plan,skip,segs,archSkip}=archivePlan(), byDir={}, depth=Math.max(segs.length,1);
  plan.forEach(x=>{const d=x.dest.split('/').slice(0,depth).join(' / '); byDir[d]=(byDir[d]||0)+1;});
  const title=segs.map(s=>t('seg_'+s)).join(' / ')||t('seg_none');
  const skipMsg=(!$('incun').checked&&skip.length?t('arch_preview_skip',{n:skip.length}):'')+
    (archSkip.length?t('arch_preview_archskip',{n:archSkip.length}):'');
  let html=`<h3>${t('arch_preview_h3',{path:title,n:plan.length,skip:skipMsg})}</h3><table>`;
  Object.entries(byDir).sort().forEach(([k,v])=>{html+=`<tr><td>${esc(k)}</td><td><b>${v}</b>${esc(t('arch_preview_noun'))}</td></tr>`;});
  if(!plan.length) html+='<tr><td>'+esc(t('arch_preview_empty'))+'</td></tr>';
  html+='</table>';
  $('archpanel').innerHTML=html; $('archpanel').classList.add('show');
}
async function doArchive(){
  const {plan}=archivePlan();
  if(!plan.length){alert(t('arch_no_items'));return;}
  if(!confirm(t('arch_confirm',{n:plan.length})))return;
  const batch_id='B'+Date.now();
  try{
    const res=await fetch('/api/archive',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({batch_id,items:plan.map(x=>({file:x.file,dest:x.dest}))})}).then(r=>r.json());
    if(res.error) throw new Error(res.error);
    if((res.moved||[]).length){lastBatchId=batch_id; $('undarch').disabled=false;}
    $('archpanel').classList.remove('show');
    await refreshFromDB();
    $('hint').textContent=t('arch_done',{n:res.moved.length,fail:res.errors.length?t('arch_fail_n',{n:res.errors.length}):''});
    refreshRawCount();
  }catch(e){alert(t('arch_fail',{err:e}));}
}
async function undoArchive(){
  if(!lastBatchId)return;
  try{
    const res=await fetch('/api/undo_archive',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({batch_id:lastBatchId})}).then(r=>r.json());
    if(res.error) throw new Error(res.error);
    if(!res.errors.length){lastBatchId='';$('undarch').disabled=true;}
    else $('undarch').disabled=false;
    await refreshFromDB();
    $('hint').textContent=t('arch_undo_done',{n:res.restored.length,fail:res.errors.length?t('arch_fail_n',{n:res.errors.length}):''});
    refreshRawCount();
  }catch(e){alert(t('arch_undo_fail',{err:e}));}
}
async function refreshRawCount(){
  try{return await loadRawFiles();}catch(e){}
}
async function refreshCSVList(){
  const list=await fetch('/api/csvs').then(r=>r.json()), s=$('servercsvs');
  s.innerHTML='<option value="">'+esc(t('load_csv'))+'</option>';
  list.forEach(n=>{const o=document.createElement('option');o.value=n;o.textContent=n;s.appendChild(o);});
  return list;
}
async function tagRaw(){
  if($('tagraw').disabled)return;
  $('tagraw').disabled=true; $('tagstatus').textContent=t('tag_starting');
  try{
    const start=await fetch('/api/tag_raw',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({gpu:$('usegpu').checked})}).then(r=>r.json());
    if(start.error) throw new Error(start.error);
    pollTimer=setInterval(async()=>{
      try{
        const st=await fetch('/api/tag_status').then(r=>r.json());
        if(st.lines&&st.lines.length)$('tagstatus').textContent=st.lines[st.lines.length-1];
        if(!st.running){
          clearInterval(pollTimer); pollTimer=null; $('tagraw').disabled=false;
          if(st.error){$('tagstatus').textContent=t('tag_failed',{err:st.error});alert(t('tag_failed',{err:st.error}));return;}
          $('tagstatus').textContent=t('tag_done',{name:st.out});
          await loadRawFiles(); await refreshCSVList(); await refreshFromDB();
          if(curView==='tagx')setTagxSrc('export');
        }
      }catch(e){clearInterval(pollTimer);pollTimer=null;$('tagraw').disabled=false;}
    },1500);
  }catch(e){$('tagraw').disabled=false;$('tagstatus').textContent='';alert(t('tag_start_fail',{err:e}));}
}
$('file').addEventListener('change',e=>{const f=e.target.files[0];if(!f)return;f.text().then(txt=>importCSVToDB(f.name,txt));});
$('servercsvs').addEventListener('change',e=>{if(e.target.value)loadServer(e.target.value);});
const drop=$('drop');
drop.addEventListener('click',()=>$('file').click());
document.addEventListener('dragover',e=>{e.preventDefault();drop.classList.add('over');});
document.addEventListener('dragleave',()=>drop.classList.remove('over'));
document.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('over');const f=e.dataTransfer.files[0];if(f&&f.name.toLowerCase().endsWith('.csv')){f.text().then(txt=>importCSVToDB(f.name,txt));}});
PHOTO_FILTER_CONTROLS.forEach(id=>$(id).addEventListener('input',render));
$('ba').onclick=()=>batchMark('pass');
$('br').onclick=()=>batchMark('reject');
$('bclear').onclick=batchClear;
$('bundo').onclick=undo;
$('bsetrating').onclick=()=>batchRating($('brating').value);
$('export').onclick=exportCSV;
$('exportindex').onclick=exportIndex;
$('openfolder').onclick=()=>fetch('/api/open_folder');
/* tidy state is initialised (and persisted) in the UI-state block at the end of this script */

/* ---- view switching ---- */
const VIEW_TITLES={photo:'nav_photo',tagx:'nav_tagx',hist:'nav_hist',audit:'nav_audit'};
let curView='photo';
function showView(name){
  curView=name;
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id==='view-'+name));
  document.querySelectorAll('.navitem').forEach(n=>n.classList.toggle('active',n.dataset.view===name));
  $('viewtitle').textContent=t(VIEW_TITLES[name]);
  if(name==='tagx'){if(!rawFiles.length)loadRawFiles().catch(()=>{});renderGalleryHead();renderTagxGrid();}
  if(name==='photo')renderGalleryHead();
}
document.querySelectorAll('.navitem').forEach(n=>n.onclick=()=>{
  showView(n.dataset.view);
  if(n.dataset.view==='hist')showExportHistory();
  if(n.dataset.view==='audit')showAudit();
});

/* ---- sidebar: detail / icon modes + drag-resize ---- */
(function(){
  const wrap=$('sidewrap');
  try{
    const w=parseInt(localStorage.getItem('side_width')||'232',10);
    if(w>=150&&w<=380)wrap.style.width=w+'px';
  }catch(e){}
  $('sideicon').onclick=()=>{
    const icons=wrap.classList.toggle('icons');
    $('sideicon').textContent=icons?'«':'»';
    try{localStorage.setItem('side_icons',icons?'1':'0');}catch(e){}
  };
  try{if(localStorage.getItem('side_icons')==='1'){wrap.classList.add('icons');$('sideicon').textContent='«';}}catch(e){}
  let drag=false,sx=0,sw=0;
  $('sidedrag').addEventListener('mousedown',e=>{
    if(wrap.classList.contains('icons'))return;
    drag=true;sx=e.clientX;sw=wrap.getBoundingClientRect().width;e.preventDefault();});
  document.addEventListener('mousemove',e=>{
    if(!drag)return;
    wrap.style.width=Math.max(150,Math.min(380,sw+(sx-e.clientX)))+'px';
  });
  document.addEventListener('mouseup',()=>{
    if(!drag)return;
    drag=false;
    try{localStorage.setItem('side_width',String(parseInt(wrap.style.width,10)||232));}catch(e){}
  });
})();

/* ---- dataset batches: import / training marks / merged export ---- */
let datasets=[];
async function loadDatasets(){
  try{
    const d=await fetch('/api/datasets').then(r=>r.json());
    datasets=d.datasets||[];
  }catch(e){datasets=[];}
  const sel=$('txds'), cur=sel.value;
  sel.innerHTML=`<option value="" data-i18n="ds_all">${esc(t('ds_all'))}</option>`+
    datasets.map(x=>`<option value="${esc(x.name)}">${esc(x.name)} (${x.images})</option>`).join('');
  sel.value=cur;
}
function closePanel(){document.querySelectorAll('.panelbox.show').forEach(p=>p.classList.remove('show'));}
function activePanel(){return document.querySelector('.view.active .panelbox')||$('archpanel');}
function panelFrame(inner){
  const p=activePanel();
  p.innerHTML=`<div style="position:sticky;top:-9px;z-index:3;background:var(--card);border-bottom:1px solid var(--border);padding:5px 0 5px;text-align:right"><button onclick="closePanel()">${esc(t('close'))} (Esc)</button></div>`+inner;
  p.classList.add('show');
}
function defaultBatchName(){
  const d=new Date(),p=n=>String(n).padStart(2,'0');
  return `import_${d.getFullYear()}${p(d.getMonth()+1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}
function showImport(){
  const p=panelFrame(`<h3>${esc(t('imp_h3'))}</h3>
  <table>
    <tr><td>${esc(t('imp_src'))}</td><td><input type="text" id="impsrc" style="width:440px" placeholder="D:\\someone_dataset\\images"></td></tr>
    <tr><td>${esc(t('imp_csv'))}</td><td><input type="text" id="impcsv" style="width:440px" placeholder="${esc(t('imp_csv_ph'))}">
        <label class="k"><input type="checkbox" id="impcopy" checked> ${esc(t('imp_copy'))}</label></td></tr>
    <tr><td>${esc(t('imp_name'))}</td><td><input type="text" id="impname" style="width:280px" value="${defaultBatchName()}"></td></tr>
  </table>
  <div class="k" id="impprev"></div>
  <div style="margin-top:8px"><button id="impscan">${esc(t('imp_scan'))}</button>
    <button id="impdo" class="primary" disabled>${esc(t('imp_apply'))}</button>
    <span class="k" id="impstat"></span></div>`);
  $('impscan').onclick=scanImport;
  $('impdo').onclick=doImport;
}
async function scanImport(){
  const src=$('impsrc').value.trim();
  if(!src){alert(t('imp_bad_src'));return;}
  $('impstat').textContent=t('imp_stat_scan');
  try{
    const d=await fetch('/api/import_dataset',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({preview:true,src})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    $('impprev').innerHTML=t('imp_preview',{n:d.images,c:(d.csvs||[]).length,fmt:d.csvs&&d.csvs.length?'csv':'images only'});
    $('impdo').disabled=false;
  }catch(e){$('impstat').textContent='';alert(String(e));return;}
  $('impstat').textContent='';
}
async function doImport(){
  const src=$('impsrc').value.trim(), name=$('impname').value.trim();
  if(!src){alert(t('imp_bad_src'));return;}
  $('impstat').textContent=t('imp_stat_run');
  try{
    const d=await fetch('/api/import_dataset',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({src,name,csv:$('impcsv').value.trim(),copy:$('impcopy').checked})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    $('impstat').textContent='';
    $('impprev').innerHTML='<b>'+esc(t('imp_done',d))+'</b>';
    await loadDatasets(); await refreshFromDB();
  }catch(e){$('impstat').textContent='';alert(String(e));}
}
function showDatasets(){
  let rows=datasets.map(x=>{
    const acts=`<button onclick="markTrained('${esc(x.name)}',1)">${esc(t('ds_mark'))}</button>
       <button onclick="markTrained('${esc(x.name)}',0)">${esc(t('ds_unmark'))}</button>`+
      (x.name==='own'?'':`<button onclick="delDataset('${esc(x.name)}')">${esc(t('ds_delete'))}</button>`);
    return `<tr><td><input type="checkbox" class="dschk" value="${esc(x.name)}" ${x.name==='own'?'checked':''}> ${esc(x.name)}</td>
      <td>${esc(x.source)}</td><td><b>${x.images}</b></td><td>${x.trained_count}</td>
      <td>${esc(x.train_status)}${x.trained_at?'<br><span class="k">'+esc(x.trained_at)+'</span>':''}</td>
      <td>${esc(x.note)}</td><td>${acts}</td></tr>`;
  }).join('');
  panelFrame(`<h3>${esc(t('ds_h3'))}</h3>
  <table><tr><th>${esc(t('ds_col_name'))}</th><th>${esc(t('ds_col_source'))}</th><th>${esc(t('ds_col_images'))}</th>
  <th>${esc(t('ds_col_trained'))}</th><th>${esc(t('ds_col_status'))}</th><th>${esc(t('ds_col_note'))}</th><th>${esc(t('ds_col_acts'))}</th></tr>${rows}</table>
  <div style="margin-top:8px"><button class="primary" onclick="exportMerged()">${esc(t('ds_export'))}</button>
  <span class="k" id="dsstat"></span></div>`);
}
async function markTrained(name,val){
  if(!confirm(t('ds_mark_confirm',{name,val:val?t('ds_mark'):t('ds_unmark')})))return;
  try{
    const d=await fetch('/api/datasets',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op:'mark',name,trained:val})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    showDatasets(); await loadDatasets(); await refreshFromDB();
    alert(val?t('ds_mark_done',{name,n:d.changed}):t('ds_unmark_done',{name,n:d.changed}));
  }catch(e){alert(String(e));}
}
async function delDataset(name){
  if(!confirm(t('ds_delete_confirm',{name})))return;
  try{
    const d=await fetch('/api/datasets',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op:'delete',name})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    showDatasets(); await loadDatasets(); await refreshFromDB();
    alert(t('ds_del_done',{name,n:d.deleted}));
  }catch(e){alert(String(e));}
}
async function exportMerged(){
  const names=[...document.querySelectorAll('.dschk:checked')].map(x=>x.value);
  if(!names.length){alert(t('ds_export'));return;}
  if(!confirm(t('exp_confirm_merged',{n:names.length,names:names.join(', ')})))return;
  const name='merged_'+timePart()+'.csv';
  try{
    const d=await fetch('/api/export_csv',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({name,datasets:names})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    await refreshCSVList();
    alert(t('ds_export_done',{n:d.count,path:d.path}));
  }catch(e){alert(String(e));}
}
$('impdata').onclick=showImport;
$('dspanel').onclick=showDatasets;

/* ---- export history & audit log pages ---- */
async function showExportHistory(){
  try{
    const d=await fetch('/api/export_history').then(r=>r.json());
    const hist=d.history||[];
    const rows=hist.map(x=>`<tr><td>${esc(x.ts)}</td><td><b>${esc(x.filename)}</b></td>
      <td>${esc(x.scope)}</td><td>${x.row_count}</td>
      <td><button onclick="delExportRecord(${x.id})">${esc(t('exphist_del'))}</button></td></tr>`).join('')||
      `<tr><td colspan="5" class="k">${esc(t('exphist_empty'))}</td></tr>`;
    $('histbody').innerHTML=`<h3 style="margin:4px 0 10px">${esc(t('exphist_h3'))}</h3>
      <table class="pagetable"><tr><th>${esc(t('col_time'))}</th><th>${esc(t('col_file'))}</th><th>${esc(t('col_scope'))}</th>
      <th>${esc(t('col_rows'))}</th><th>${esc(t('col_acts'))}</th></tr>${rows}</table>`;
    $('histstat').textContent=t('hist_count',{n:hist.length});
  }catch(e){alert(String(e));}
}
async function delExportRecord(id){
  if(!confirm(t('exphist_del_confirm',{id})))return;
  try{
    const d=await fetch('/api/export_history',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op:'delete',id})}).then(r=>r.json());
    if(d.error)throw new Error(d.error);
    await showExportHistory();
  }catch(e){alert(String(e));}
}
async function showAudit(){
  try{
    const d=await fetch('/api/audit').then(r=>r.json());
    const log=d.log||[];
    const rows=log.map(x=>`<tr><td>${esc(x.ts)}</td><td><b>${esc(x.action)}</b></td>
      <td>${esc(x.detail)}</td><td>${x.row_count}</td></tr>`).join('')||
      `<tr><td colspan="4" class="k">${esc(t('audit_empty'))}</td></tr>`;
    $('auditbody').innerHTML=`<h3 style="margin:4px 0 10px">${esc(t('audit_h3'))}</h3>
      <table class="pagetable"><tr><th>${esc(t('col_time'))}</th><th>${esc(t('col_action'))}</th>
      <th>${esc(t('col_detail'))}</th><th>${esc(t('col_rows'))}</th></tr>${rows}</table>`;
    $('auditstat').textContent=t('hist_count',{n:log.length});
  }catch(e){alert(String(e));}
}
$('exphist').onclick=showExportHistory;
$('auditbtn').onclick=showAudit;
$('openfolder2').onclick=()=>fetch('/api/open_folder');

$('tagraw').onclick=tagRaw;
$('prevarch').onclick=showArchivePreview;
$('doarch').onclick=doArchive;
$('undarch').onclick=undoArchive;
$('openarch').onclick=()=>fetch('/api/open_archive');
let lastCaps=null;
function applyGpuMode(){
  const m=$('gpumode').value;
  $('usegpu').disabled=(m==='cpu')||!lastCaps||!lastCaps.gpu;
  if(m==='cpu')$('usegpu').checked=false;
  else if(m==='gpu')$('usegpu').checked=true;
  else $('usegpu').checked=!!(lastCaps&&lastCaps.gpu);
}
function applyCaps(d){
  lastCaps=d;
  $('rawcount').textContent=d.raw_count;
  $('tagstatus').title=d.detail||'';
  if(d.gpu){
    $('gpulabel').style.display='';
    $('gpuname').textContent=t(d.backend==='rocm'?'gpu_accel_rocm':'gpu_accel_cuda');
  } else $('gpulabel').style.display='none';
  applyGpuMode();
}
$('gpumode').addEventListener('change',e=>{
  fetch('/api/gpu_mode',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({mode:e.target.value})}).then(r=>r.json()).then(applyGpuMode);
});
$('redetect').onclick=async()=>{
  $('tagstatus').textContent=t('detect_gpu');
  try{applyCaps(await fetch('/api/redetect',{method:'POST'}).then(r=>r.json()));$('tagstatus').textContent=t('detect_done');}
  catch(e){$('tagstatus').textContent=t('detect_fail',{err:e});}
};
$('langsel').addEventListener('change',e=>{
  LANG=e.target.value;
  try{localStorage.setItem('tagger_lang',LANG);}catch(err){}
  applyI18n(); setTidy(document.body.classList.contains('tidy')); refreshCSVList(); if(lastCaps) applyCaps(lastCaps); render();
  if(curView==='tagx')renderTagxGrid();
  showView(curView);
  if($('modal').classList.contains('show'))renderModal();
});
applyI18n();
fetch('/api/capabilities').then(r=>r.json()).then(applyCaps);
fetch('/api/gpu_status').then(r=>r.json()).then(d=>{
  $('gpumode').value=d.mode||'auto';
  applyGpuMode();
  if(!d.gpu_ready && d.vendors && d.vendors.length){
    const v=d.vendors.includes('nvidia')?'NVIDIA':'AMD';
    $('tagstatus').textContent=t('gpu_dep_missing',{vendor:v});
    $('tagstatus').title=(d.messages||[]).join('\n');
  }
});
fetch('/api/archives').then(r=>r.json()).then(d=>{
  if(d.batches&&d.batches.length){lastBatchId=d.batches[0];$('undarch').disabled=false;}
}).catch(()=>{});
$('close').onclick=()=>$('modal').classList.remove('show');
$('modal').addEventListener('click',e=>{if(e.target===$('modal'))$('modal').classList.remove('show');});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){
    if($('archpanel').classList.contains('show')){closePanel();return;}
    $('modal').classList.remove('show');return;
  }
  if($('modal').classList.contains('show')){
    if(modalList[modalIdx]&&modalList[modalIdx].__raw){
      if(e.key==='ArrowRight'){e.preventDefault();modalStep(1);}
      else if(e.key==='ArrowLeft'){e.preventDefault();modalStep(-1);}
      return;
    }
    const k=e.key.toLowerCase();
    if(modalCanMark&&(k==='a'||k==='1')){e.preventDefault();modalMark('pass');}
    else if(modalCanMark&&(k==='d'||k==='3')){e.preventDefault();modalMark('reject');}
    else if(modalCanMark&&(k==='s'||k==='2')){e.preventDefault();modalMark('review');}
    else if(e.key==='ArrowRight'){e.preventDefault();modalStep(1);}
    else if(e.key==='ArrowLeft'){e.preventDefault();modalStep(-1);}
  }
});
refreshFromDB().then(d=>{
  $('hint').textContent=t('hint_db_loaded',{n:d.rows.length});
});
loadDatasets();
refreshCSVList();
fetch('/api/history').then(r=>r.json()).then(d=>{
  if(d.batches&&d.batches.length){lastStateBatch=d.batches[0].batch_id;$('bundo').disabled=false;}
}).catch(()=>{});

/* ---- page split: Photo management = in-library review, Tagging & export = ingest/output ---- */
let rawFiles=[], tagxSrc='export';
try{const s=localStorage.getItem('tagx_src');if(s==='raw'||s==='export')tagxSrc=s;}catch(e){}
function exportScopeRows(){return $('expscope')&&$('expscope').value==='all'?rows:tagxShown;}
function exportScopeKey(){return $('expscope')&&$('expscope').value==='all'?'rows':'tagx';}
/* keep the export preview order stable while marking (rows get re-sorted on every state change) */
let tagxOrderKey='', tagxOrder=[];
function tagxList(){
  const list=exportScopeRows(), kind=exportScopeKey();
  const sig=kind+'|'+list.map(r=>String(r.id)).sort().join(',');
  if(sig!==tagxOrderKey){tagxOrderKey=sig;tagxOrder=list.map(r=>String(r.id));}
  const byId=new Map(list.map(r=>[String(r.id),r]));
  return tagxOrder.map(id=>byId.get(id)).filter(Boolean);
}
function openTagxModal(i){
  modalList=tagxList().slice(); modalIdx=i; modalCanMark=true;
  renderModal(); $('modal').classList.add('show');
}
function setTagxSrc(v){
  tagxSrc=v==='export'?'export':'raw';
  try{localStorage.setItem('tagx_src',tagxSrc);}catch(e){}
  renderGalleryHead(); renderTagxGrid();
}
async function loadRawFiles(){
  const d=await fetch('/api/raw').then(r=>r.json());
  rawFiles=d.paths||(d.files||[]).map(n=>d.dir+'\\'+n);
  if($('rawcount'))$('rawcount').textContent=d.count;
  if(curView==='tagx'&&tagxSrc==='raw')renderTagxGrid();
  renderGalleryHead();
  return d;
}
function gotoFilter(id){
  const el=$(id);
  if(el){try{el.focus();el.scrollIntoView({block:'center'});}catch(e){}}
}
function renderFilterChips(){
  const box=$('filterchips'); if(!box)return;
  if(tagxSrc!=='export'){box.innerHTML='';box.style.display='none';return;}
  box.style.display='flex';
  if($('expscope').value==='all'){
    box.innerHTML='<span class="k">'+esc(t('gx_filters'))+(LANG==='zh'?'：':': ')+'</span>'+
      '<button class="fchip none" onclick="gotoFilter(\'expscope\')">'+esc(t('gx_scope_all_hint'))+'</button>';
    return;
  }
  const chips=[];
  TAGX_FILTER_CONTROLS.forEach(id=>{
    const el=$(id); if(!el)return;
    const v=String(el.value||'').trim(); if(!v)return;
    const label=el.tagName==='SELECT'&&el.selectedOptions[0]?el.selectedOptions[0].textContent:v;
    chips.push('<button class="fchip" onclick="gotoFilter(\''+id+'\')" title="'+esc(t('gx_filters'))+'">'+esc(label)+'</button>');
  });
  if(!chips.length)chips.push('<button class="fchip none" onclick="gotoFilter(\'txq\')">'+esc(t('gx_nofilter'))+'</button>');
  box.innerHTML='<span class="k">'+esc(t('gx_filters'))+(LANG==='zh'?'：':': ')+'</span>'+chips.join('');
}
function renderGalleryHead(){
  const ph=$('photoheadstat');
  if(ph)ph.textContent=t('gx_photo_hint',{n:shown.length});
  const hint=$('tagxhint'), br=$('gxraw'), be=$('gxexport');
  if(!hint||!br||!be)return;
  br.classList.toggle('on',tagxSrc==='raw'); be.classList.toggle('on',tagxSrc==='export');
  hint.textContent=tagxSrc==='raw'
    ?t('gx_raw_hint',{n:rawFiles.length})
    :t('gx_export_hint',{n:exportScopeRows().length,scope:$('expscope').value==='all'?t('exp_all'):t('exp_filtered')});
  if($('tagxbulk'))$('tagxbulk').style.display=tagxSrc==='export'?'flex':'none';
  if($('txquick'))$('txquick').style.display=tagxSrc==='export'?'flex':'none';
  const scopeAll=$('expscope').value==='all';
  ['txpending','txreview','txreject'].forEach(id=>{const b=$(id);if(b){b.disabled=scopeAll;b.title=scopeAll?t('gx_quick_disabled'):'';}});
  $('txpending').classList.toggle('on',$('txhst').value==='__none');
  $('txreview').classList.toggle('on',$('txhst').value==='review');
  $('txreject').classList.toggle('on',$('txhst').value==='reject');
  renderFilterChips();
}
function tileImg(p){return '/img?path='+encodeURIComponent(p)+'&thumb=1';}
/* ---- marking from the tagging page: same applyState, keyed by row id (no index drift) ---- */
function rowById(id){return rows.find(r=>String(r.id)===String(id));}
function gxMark(id,val){
  const r=rowById(id); if(!r)return;
  applyState([r.id],{human_status:val},t('hint_marked',{val:t(HUMAN_KEY[val]||val)}));
}
function gxMarkRating(id,val){
  const r=rowById(id); if(!r)return;
  applyState([r.id],{human_rating:val},val?t('hint_rating',{val:t(RATING_KEY[val]||val)}):t('hint_rating_reset'));
}
function gxBulkMark(val){
  const ids=tagxList().map(r=>r.id); if(!ids.length)return;
  if(!confirm(t('bulk_confirm',{n:ids.length,val:t(HUMAN_KEY[val]||val)})))return;
  applyState(ids,{human_status:val},t('hint_batch',{val:t(HUMAN_KEY[val]||val),n:ids.length}));
}
function gxBulkClear(){
  const ids=tagxList().filter(r=>r.human_status).map(r=>r.id);
  if(!ids.length)return;
  if(!confirm(t('bulk_confirm_clear',{n:ids.length})))return;
  applyState(ids,{human_status:''},t('hint_cleared',{n:ids.length}));
}
function clearTagxFilters(){
  TAGX_FILTER_CONTROLS.forEach(id=>{
    const el=$(id); if(!el)return;
    el.value='';
    if(el.tagName==='SELECT'&&el.value)el.selectedIndex=0;
  });
  render();
}
function renderTagxGrid(){
  const g=$('tagxgrid'); if(!g)return;
  if(tagxSrc==='raw'){
    if(!rawFiles.length){g.innerHTML='<div class="empty">'+esc(t('gx_empty_raw'))+'</div>';return;}
    g.innerHTML=rawFiles.map((p,i)=>`<div class="tile">
      <div class="thumb" onclick="openModalRaw(${i})"><img loading="lazy" src="${tileImg(p)}" onerror="imgError(this)"><span class="badge review">${esc(t('gx_untagged'))}</span></div>
      <div class="tmeta"><div class="name" title="${esc(p)}">${esc(p.split(/[\\/]/).pop())}</div><div class="tline">${esc(t('gx_raw'))} · ${esc(t('gx_untagged'))}</div></div>
    </div>`).join('');
  }else{
    const list=tagxList();
    if(!list.length){g.innerHTML='<div class="empty">'+esc(t('gx_empty_export'))+'</div>';return;}
    g.innerHTML=list.map((r,i)=>{
      const hc=r.human_status?`<span class="badge human ${humanCls(r.human_status)}">${esc(t(HUMAN_KEY[r.human_status]||r.human_status))}</span>`:'';
      const gid=esc(String(r.id));
      const cls=r.human_status==='pass'?'s-pass':r.human_status==='reject'?'s-reject':'';
      return `<div class="tile${cls?' '+cls:''}">
      <div class="thumb" onclick="openTagxModal(${i})"><img loading="lazy" src="${tileImg(r.file)}" onerror="imgError(this)"><span class="badge">${esc(r.rating||'—')}</span>${hc}</div>
      <div class="tmeta"><div class="name" title="${esc(r.file)}">${esc(r.file.split(/[\\/]/).pop())}</div><div class="tline"><b>${esc(r.top_character||'—')}</b> · ${esc(r.rating||'—')}</div></div>
      <div class="acts" title="${esc(t('gx_mark_hint'))}">
        <button class="${r.human_status==='pass'?'sel ok':''}" onclick="gxMark('${gid}','pass')">${esc(t('card_pass'))}</button>
        <button class="${r.human_status==='review'?'sel review':''}" onclick="gxMark('${gid}','review')">${esc(t('card_maybe'))}</button>
        <button class="${r.human_status==='reject'?'sel reject':''}" onclick="gxMark('${gid}','reject')">${esc(t('card_reject'))}</button>
      </div>
      <div class="racts" title="${esc(t('manual_rating_title'))}">
        ${RATING_BTN.map(([v,lab])=>`<button class="${r.rating===v?'sel '+lab:''}" onclick="gxMarkRating('${gid}','${v}')">${lab}</button>`).join('')}
        <button class="${!r.human_rating?'sel':''}" onclick="gxMarkRating('${gid}','')" title="${esc(t('rating_reset_title'))}">↺</button>
      </div></div>`;
    }).join('');
  }
}
function openModalRaw(i){
  modalList=rawFiles.map(p=>({file:p,__raw:true}));
  modalIdx=i; modalCanMark=false; renderModalRaw(); $('modal').classList.add('show');
}
function renderModalRaw(){
  const r=modalList[modalIdx]; if(!r||!r.__raw)return;
  $('mimg').src='/img?path='+encodeURIComponent(r.file);
  $('mscroll').innerHTML='<h2>'+esc(r.file.split(/[\\/]/).pop())+'</h2><table>'+
    '<tr><td>'+esc(t('gx_raw'))+'</td><td>'+esc(t('gx_untagged'))+'</td></tr>'+
    '<tr><td>path</td><td>'+esc(r.file)+'</td></tr></table>';
  $('mfoot').innerHTML='<div class="k" style="margin-bottom:6px">'+esc(t('gx_raw_modal_tip'))+'</div>'+
    '<div class="mnav"><button onclick="modalStep(-1)">'+esc(t('modal_prev'))+'</button>'+
    '<span class="k" style="align-self:center">'+(modalIdx+1)+' / '+modalList.length+'</span>'+
    '<button onclick="modalStep(1)">'+esc(t('modal_next'))+'</button></div>';
}
$('gxraw').onclick=()=>setTagxSrc('raw');
$('gxexport').onclick=()=>setTagxSrc('export');
TAGX_FILTER_CONTROLS.forEach(id=>$(id).addEventListener('input',render));
function txQuickScope(val){$('txhst').value=val;render();if(tagxSrc==='export')renderTagxGrid();}
$('txpending').onclick=()=>txQuickScope('__none');
$('txreview').onclick=()=>txQuickScope('review');
$('txreject').onclick=()=>txQuickScope('reject');
$('txclear').onclick=()=>clearTagxFilters();
$('gxbp').onclick=()=>gxBulkMark('pass');
$('gxbr').onclick=()=>gxBulkMark('review');
$('gxbx').onclick=()=>gxBulkMark('reject');
$('gxbc').onclick=()=>gxBulkClear();

$('expscope').addEventListener('change',()=>render());
loadRawFiles().catch(()=>{});

/* ---- visual polish: light/dark theme (persisted, no i18n keys touched) ---- */
(function(){
  const btn=$('themetoggle'), ic=$('themeicon');
  function setTheme(v){
    document.body.classList.toggle('light',v==='light');
    ic.textContent=v==='light'?'☀':'☾';
    btn.title=v==='light'?'切换深色 / Dark mode':'切换浅色 / Light mode';
    try{localStorage.setItem('tagger_theme',v);}catch(e){}
  }
  let saved='dark';
  try{saved=localStorage.getItem('tagger_theme')||'dark';}catch(e){}
  setTheme(saved);
  btn.onclick=()=>setTheme(document.body.classList.contains('light')?'dark':'light');
})();

/* Advanced toolbars live on Tagging & export and are wired in the UI-state block below. */

/* ---- persisted UI state: tidy, per-page advanced tools, collapsible walls ---- */
(function(){
  function setTidy(on){
    document.body.classList.toggle('tidy',on);
    const b=$('tidy');
    b.dataset.i18n=on?'tidy_show':'tidy';
    b.textContent=t(b.dataset.i18n);
    try{localStorage.setItem('tagger_tidy',on?'1':'0');}catch(e){}
  }
  window.setTidy=setTidy;
  // Filter bars and photo walls stay visible on first load; only advanced toolbars start collapsed.
  // Users may collapse a wall via its icon button, and that choice is remembered.
  let tidy='0';
  try{const v=localStorage.getItem('tagger_tidy');if(v==='0'||v==='1')tidy=v;}catch(e){}
  setTidy(tidy==='1');
  $('tidy').onclick=()=>setTidy(!document.body.classList.contains('tidy'));

  const txbtn=$('txadvtoggle');
  function setTxAdv(open){
    if(open&&document.body.classList.contains('tidy'))setTidy(false);
    document.body.classList.toggle('tx-adv-collapsed',!open);
    txbtn.dataset.i18n=open?'adv_less':'adv_more';
    txbtn.textContent=t(txbtn.dataset.i18n);
    try{localStorage.setItem('tagger_txadv_open',open?'1':'0');}catch(e){}
  }
  let txopen=false;
  try{txopen=localStorage.getItem('tagger_txadv_open')==='1';}catch(e){}
  setTxAdv(txopen);
  txbtn.onclick=()=>setTxAdv(document.body.classList.contains('tx-adv-collapsed'));

  const WALLS=[{p:'photo',cls:'wall-photo-off'},{p:'tagx',cls:'wall-tagx-off'}];
  function setWall(w,open,refresh){
    document.body.classList.toggle(w.cls,!open);
    try{localStorage.setItem('tagger_wall2_'+w.p,open?'1':'0');}catch(e){}
    if(refresh&&open){render();if(curView==='tagx'&&w.p==='tagx')renderTagxGrid();}
  }
  WALLS.forEach(w=>{
    let open=true;
    try{const v=localStorage.getItem('tagger_wall2_'+w.p);if(v==='0'||v==='1')open=v==='1';}catch(e){}
    setWall(w,open,false);
    $('wall'+w.p).onclick=()=>setWall(w,document.body.classList.contains(w.cls),true);
  });
  // A persisted open advanced toolbar must not be suppressed by a persisted tidy state.
  if(!document.body.classList.contains('tx-adv-collapsed'))setTidy(false);
})();
</script>
</body>
</html>"""


def raw_images():
    if not RAW_DIR.exists():
        return []
    return sorted(p for p in RAW_DIR.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def archive_entries():
    if not ARCHIVE_LOG.exists():
        return []
    out = []
    for line in ARCHIVE_LOG.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def write_archive_entries(entries):
    """Atomically rewrite the compatibility log while holding ARCHIVE_LOCK."""
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVE_LOG.with_name(ARCHIVE_LOG.name + ".tmp")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")
    os.replace(tmp, ARCHIVE_LOG)


def append_archive_entry(entry):
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    with ARCHIVE_LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")
        log.flush()


def drop_archive_entry(entry):
    """Remove one write-ahead log entry after a failed DB commit was compensated."""
    entries = archive_entries()
    key = (entry.get("batch_id"), entry.get("from"), entry.get("to"))
    for i in range(len(entries) - 1, -1, -1):
        cur = entries[i]
        if (cur.get("batch_id"), cur.get("from"), cur.get("to")) == key:
            del entries[i]
            break
    write_archive_entries(entries)


def archive_path_map():
    """Original raw path -> current archived path, based on the archive log."""
    return {e["from"]: e["to"] for e in archive_entries()
            if e.get("from") and e.get("to")}


def db():
    return DB_CONN if DB_CONN is not None else tagger_db.connect(DB_PATH or (BASE_DIR / "data" / "tagger.db"))


def db_summary():
    conn = db()
    return {
        "total": conn.execute("SELECT COUNT(*) FROM images").fetchone()[0],
        "archived": conn.execute("SELECT COUNT(*) FROM images WHERE archived=1").fetchone()[0],
        "unarchived": conn.execute("SELECT COUNT(*) FROM images WHERE archived=0").fetchone()[0],
        "human_none": conn.execute("SELECT COUNT(*) FROM images WHERE human_status=''").fetchone()[0],
        "tags": conn.execute("SELECT COUNT(*) FROM image_tags").fetchone()[0],
    }


PROBE_CODE = (
    "import torch;"
    "print('CUDA', torch.cuda.is_available());"
    "print('HIP', getattr(torch.version, 'hip', None));"
    "print('VER', torch.__version__)"
)


def candidate_pythons():
    """Collect Python interpreters that might have a CUDA/ROCm torch build."""
    out = []

    def add(p):
        try:
            p = Path(str(p).strip().strip('"\''))
            if p.is_file() and p not in out:
                out.append(p)
        except Exception:
            pass

    add(BASE_DIR / "python_gpu" / "python.exe")
    cfg = BASE_DIR / "gpu_python.txt"
    if cfg.exists():
        for line in cfg.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.strip().startswith("#"):
                add(line)
    if os.environ.get("TAGGER_GPU_PYTHON"):
        add(os.environ["TAGGER_GPU_PYTHON"])
    rels = [
        "StabilityMatrix/Data/Packages/ComfyUI/venv/Scripts/python.exe",
        "ComfyUI/venv/Scripts/python.exe",
        "ComfyUI_windows_portable/python_embeded/python.exe",
        "ComfyUI_windows_portable/venv/Scripts/python.exe",
    ]
    # Common first-level container folders across Windows drives (generic, not machine-specific)
    prefixes = ("", "ai", "Apps", "Software", "Tools", "Dev", "Programs", "Games")
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = Path(letter + ":/")
        if not root.exists():
            continue
        for prefix in prefixes:
            base = root / prefix if prefix else root
            for rel in rels:
                add(base / rel)
    add(sys.executable)
    return out[:24]


def probe_python(py: Path):
    """Return {backend, python, torch} if this interpreter has working GPU torch."""
    try:
        r = subprocess.run(
            [str(py), "-c", PROBE_CODE], capture_output=True, text=True,
            timeout=25, encoding="utf-8", errors="replace",
        )
        if r.returncode != 0:
            return None
        info = dict(line.split(" ", 1) for line in r.stdout.strip().splitlines() if " " in line)
        if info.get("CUDA") != "True":
            return None
        hip = info.get("HIP", "None")
        backend = "rocm" if hip and hip != "None" else "cuda"
        return {"backend": backend, "python": str(py), "torch": info.get("VER", "")}
    except Exception:
        return None


def detect_gpu():
    global GPU_INFO
    for py in candidate_pythons():
        hit = probe_python(py)
        if hit:
            name = "AMD ROCm" if hit["backend"] == "rocm" else "NVIDIA CUDA"
            hit["detail"] = f"{name} · {hit['torch']} · {hit['python']}"
            GPU_INFO = hit
            return GPU_INFO
    GPU_INFO = {"backend": "cpu", "python": "", "torch": "",
                "detail": "未检测到 CUDA/ROCm 版 torch，使用便携 CPU；可在 gpu_python.txt 指定带 GPU torch 的 Python"}
    return GPU_INFO


def run_tagger(gpu: bool):
    global TAG_STATE
    TAG_STATE = {"running": True, "lines": [], "out": "", "error": ""}
    try:
        files = raw_images()
        if not files:
            raise RuntimeError("data/raw 中没有图片" if LANG == "zh" else "No images in data/raw")
        out = TAG_DIR / ("auto_" + time.strftime("%Y%m%d_%H%M%S") + ".csv")
        if GPU_MODE == "cpu":
            gpu = False
        use_gpu = gpu and GPU_INFO.get("backend") in ("cuda", "rocm") and Path(GPU_INFO["python"]).is_file()
        py = GPU_INFO["python"] if use_gpu else sys.executable
        cmd = [py, str(BASE_DIR / "tagger_filter.py"),
               "--input", str(RAW_DIR), "--out", str(out), "--lang", LANG]
        if use_gpu:
            cmd += ["--device", "cuda"]
        if LANG == "zh":
            label = ("GPU " + ("ROCm" if GPU_INFO["backend"] == "rocm" else "CUDA")) if use_gpu else "便携 CPU"
            TAG_STATE["lines"].append("启动：" + label + f"，共 {len(files)} 张")
        else:
            label = ("GPU " + ("ROCm" if GPU_INFO["backend"] == "rocm" else "CUDA")) if use_gpu else "Portable CPU"
            TAG_STATE["lines"].append("Starting: " + label + f", {len(files)} images")
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", cwd=str(BASE_DIR),
        )
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                TAG_STATE["lines"].append(line)
                if len(TAG_STATE["lines"]) > 60:
                    TAG_STATE["lines"] = TAG_STATE["lines"][-60:]
        code = proc.wait()
        if code != 0:
            raise RuntimeError(("打标进程退出码 " if LANG == "zh" else "Tagger exited with code ") + str(code))
        TAG_STATE["out"] = out.name
        with DB_LOCK:
            tagger_db.import_csv(db(), out, preserve_human=True, source="tag", archive_root=ARCHIVE_DIR)
    except Exception as exc:
        TAG_STATE["error"] = str(exc)
    finally:
        TAG_STATE["running"] = False


def safe_dest(rel: str):
    rel = str(rel).replace("\\", "/").strip("/")
    if not rel or ".." in rel.split("/") or rel.startswith("/") or ":" in rel:
        raise ValueError("非法归档路径")
    target = (ARCHIVE_DIR / rel).resolve()
    if ARCHIVE_DIR.resolve() not in target.parents and target != ARCHIVE_DIR.resolve():
        raise ValueError("归档路径越界")
    return target


def move_one(src: Path, target: Path):
    """Move src to target without overwriting; return actual destination."""
    target.parent.mkdir(parents=True, exist_ok=True)
    final = target
    if final.exists():
        stem, suffix = target.stem, target.suffix
        n = 1
        while True:
            final = target.with_name(f"{stem}_{n}{suffix}")
            if not final.exists():
                break
            n += 1
    shutil.move(str(src), str(final))
    return final


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_bytes(self, data, ctype="application/octet-stream", code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, code=200):
        self.send_bytes(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json", code)

    def read_json(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        if u.path == "/":
            self.send_bytes(HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if u.path == "/api/open_folder":
            try:
                TAG_DIR.mkdir(parents=True, exist_ok=True)
                os.startfile(str(TAG_DIR))
                self.send_bytes(b"ok", "text/plain")
            except Exception as e:
                self.send_bytes(str(e).encode("utf-8"), code=500)
            return
        if u.path == "/api/open_archive":
            try:
                ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
                os.startfile(str(ARCHIVE_DIR))
                self.send_bytes(b"ok", "text/plain")
            except Exception as e:
                self.send_bytes(str(e).encode("utf-8"), code=500)
            return
        if u.path == "/api/gpu_status":
            try:
                st = gpu_setup.status(LANG)
                st["mode"] = load_gpu_mode()
                st["gpu_detected"] = GPU_INFO["backend"] in ("cuda", "rocm")
                self.send_json(st)
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if u.path == "/api/capabilities":
            self.send_json({"gpu": GPU_INFO["backend"] in ("cuda", "rocm"),
                            "backend": GPU_INFO["backend"], "detail": GPU_INFO["detail"],
                            "raw_count": len(raw_images()), **db_summary()})
            return
        if u.path == "/api/images":
            filters = {k: qs.get(k, [""])[0] for k in ("ast", "hst", "rst", "jst", "aist", "arc", "q")}
            with DB_LOCK:
                out = tagger_db.query_images(db(), filters)
            out["summary"] = db_summary()
            self.send_json(out)
            return
        if u.path == "/api/db_info":
            self.send_json(db_summary())
            return
        if u.path == "/api/three_library":
            with DB_LOCK:
                self.send_json(tagger_db.three_library(db()))
            return
        if u.path == "/api/history":
            with DB_LOCK:
                rows = db().execute(
                    "SELECT batch_id, source, COUNT(*) AS n, MAX(ts) AS ts, MAX(id) AS latest_id "
                    "FROM state_history WHERE source='ui' AND batch_id!='' "
                    "GROUP BY batch_id ORDER BY latest_id DESC LIMIT 10").fetchall()
                self.send_json({"batches": [dict(r) for r in rows]})
            return
        if u.path == "/api/raw":
            imgs = raw_images()
            self.send_json({"dir": str(RAW_DIR), "count": len(imgs),
                            "files": [p.name for p in imgs[:200]],
                            "paths": [str(p) for p in imgs[:200]]})
            return
        if u.path == "/api/tag_status":
            self.send_json({"running": TAG_STATE["running"], "lines": TAG_STATE["lines"][-15:],
                            "out": TAG_STATE["out"], "error": TAG_STATE["error"]})
            return
        if u.path == "/api/archives":
            entries = archive_entries()
            self.send_json({"dir": str(ARCHIVE_DIR),
                            "count": len([p for p in ARCHIVE_DIR.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS]) if ARCHIVE_DIR.exists() else 0,
                            "log_count": len(entries),
                            "batches": sorted({e.get("batch_id", "") for e in entries}, reverse=True)[:10]})
            return
        if u.path == "/api/csvs":
            files = sorted(p.name for p in TAG_DIR.glob("*.csv")) if TAG_DIR.exists() else []
            self.send_bytes(json.dumps(files, ensure_ascii=False).encode("utf-8"), "application/json")
            return
        if u.path == "/api/datasets":
            with DB_LOCK:
                self.send_bytes(json.dumps({"datasets": tagger_db.list_datasets(db())},
                                           ensure_ascii=False).encode("utf-8"), "application/json")
            return
        if u.path == "/api/audit":
            with DB_LOCK:
                self.send_bytes(json.dumps({"log": tagger_db.recent_audit(db(), 300)},
                                           ensure_ascii=False).encode("utf-8"), "application/json")
            return
        if u.path == "/api/export_history":
            with DB_LOCK:
                self.send_bytes(json.dumps({"history": tagger_db.list_export_history(db())},
                                           ensure_ascii=False).encode("utf-8"), "application/json")
            return
        if u.path == "/api/csv_info":
            fmap = archive_path_map()
            out = []
            for p in sorted(TAG_DIR.glob("*.csv")) if TAG_DIR.exists() else []:
                try:
                    with p.open(encoding="utf-8-sig", newline="") as f:
                        files = [r.get("file", "") for r in csv.DictReader(f)]
                except Exception:
                    files = []
                valid = sum(1 for fp in files if fp and Path(fp).is_file())
                rec = sum(1 for fp in files if fp and not Path(fp).is_file()
                          and fmap.get(fp) and Path(fmap[fp]).is_file())
                out.append({"name": p.name, "mtime": p.stat().st_mtime,
                            "rows": len(files), "valid": valid, "recoverable": rec})
            self.send_bytes(json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json")
            return
        if u.path == "/api/csv":
            name = qs.get("name", [""])[0]
            if not SAFE_NAME.match(name) or not name.lower().endswith(".csv"):
                self.send_bytes(b"bad name", code=400)
                return
            p = TAG_DIR / name
            if not p.exists():
                self.send_bytes(b"not found", code=404)
                return
            self.send_bytes(p.read_bytes(), "text/csv; charset=utf-8")
            return
        if u.path == "/img":
            raw = qs.get("path", [""])[0]
            path = Path(raw)
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
                self.send_bytes(b"not found", code=404)
                return
            thumb = qs.get("thumb", ["0"])[0] == "1"
            if thumb:
                THUMB_DIR.mkdir(parents=True, exist_ok=True)
                key = hashlib.md5(str(path).encode("utf-8")).hexdigest() + ".jpg"
                cache = THUMB_DIR / key
                if not cache.exists():
                    try:
                        with Image.open(path) as im:
                            im = ImageOps.exif_transpose(im).convert("RGB")
                            im.thumbnail((420, 420))
                            im.save(cache, "JPEG", quality=82)
                    except Exception:
                        self.send_bytes(b"bad image", code=500)
                        return
                path = cache
            ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            self.send_bytes(path.read_bytes(), ctype)
            return
        self.send_bytes(b"not found", code=404)

    def do_POST(self):
        if self.path == "/api/gpu_mode":
            try:
                data = self.read_json()
                mode = save_gpu_mode(str(data.get("mode") or "auto"))
                self.send_json({"mode": mode, "gpu": GPU_INFO["backend"] in ("cuda", "rocm")})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/redetect":
            info = detect_gpu()
            self.send_json({"gpu": info["backend"] in ("cuda", "rocm"),
                            "backend": info["backend"], "detail": info["detail"],
                            "raw_count": len(raw_images())})
            return
        if self.path == "/api/tag_raw":
            try:
                data = self.read_json()
                if TAG_STATE["running"]:
                    self.send_json({"error": "打标任务正在运行"}, code=409)
                    return
                threading.Thread(target=run_tagger, args=(bool(data.get("gpu")),), daemon=True).start()
                with DB_LOCK:
                    tagger_db.log_audit(db(), "tag_raw_start", "gpu" if data.get("gpu") else "cpu", 0)
                self.send_json({"started": True})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/archive":
            try:
                data = self.read_json()
                batch_id = str(data.get("batch_id") or time.strftime("%Y%m%d_%H%M%S"))
                moved, errors = [], []
                with ARCHIVE_LOCK:
                    prepared = []
                    for item in data.get("items", []):
                        try:
                            src = Path(item["file"])
                            if not src.is_file() or src.suffix.lower() not in IMAGE_EXTS:
                                raise ValueError("源文件不存在或不是图片")
                            if ARCHIVE_DIR.resolve() in src.resolve().parents:
                                raise ValueError("源文件已在归档目录，不重复归档")
                            target = safe_dest(item["dest"])
                            with DB_LOCK:
                                cur = db().execute("SELECT id,archived FROM images WHERE file=?",
                                                   (str(src),)).fetchone()
                            if cur is None:
                                raise ValueError("图片尚未登记到 SQLite")
                            if cur["archived"]:
                                raise ValueError("数据库已标记为归档，不重复归档")
                            prepared.append((item, src, target))
                        except Exception as e:
                            errors.append({"file": item.get("file", ""), "error": str(e)})
                    for item, src, target in prepared:
                        entry, final, logged = None, None, False
                        try:
                            final = move_one(src, target)
                            entry = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "batch_id": batch_id,
                                     "from": str(src), "to": str(final), "dest": item["dest"]}
                            append_archive_entry(entry)
                            logged = True
                            move = dict(entry)
                            move["archive_group"] = tagger_db.archive_group_from_path(final, ARCHIVE_DIR)
                            with DB_LOCK:
                                tagger_db.archive_commit(db(), batch_id, [move], archive_root=ARCHIVE_DIR)
                            moved.append(entry)
                        except Exception as e:
                            problem = str(e)
                            compensated = False
                            if final is not None and final.exists() and not src.exists():
                                try:
                                    src.parent.mkdir(parents=True, exist_ok=True)
                                    shutil.move(str(final), str(src))
                                    compensated = True
                                except Exception as rollback_error:
                                    problem += "；文件补偿回滚失败：%s" % rollback_error
                            if logged and compensated:
                                try:
                                    drop_archive_entry(entry)
                                except Exception as log_error:
                                    problem += "；日志补偿失败：%s" % log_error
                            errors.append({"file": item.get("file", ""), "error": problem})
                    with DB_LOCK:
                        tagger_db.log_audit(db(), "archive" if moved else "archive_empty",
                                            batch_id, len(moved))
                self.send_json({"batch_id": batch_id, "moved": moved, "errors": errors})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/undo_archive":
            try:
                data = self.read_json()
                restored, errors = [], []
                with ARCHIVE_LOCK:
                    entries = archive_entries()
                    batch_id = data.get("batch_id") or (entries[-1].get("batch_id", "") if entries else "")
                    undo = [e for e in entries if e.get("batch_id") == batch_id]
                    for e in reversed(undo):
                        src, dst = Path(e["to"]), Path(e["from"])
                        try:
                            if not src.is_file():
                                raise ValueError("归档文件已不存在")
                            if dst.exists():
                                raise ValueError("原位置已有同名文件")
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(src), str(dst))
                            try:
                                with DB_LOCK:
                                    changed = tagger_db.undo_archive_batch(
                                        db(), batch_id, moves=[{"from": e["from"], "to": e["to"]}])
                                if len(changed) != 1:
                                    raise ValueError("SQLite 归档记录与当前路径不一致")
                            except Exception as db_error:
                                try:
                                    shutil.move(str(dst), str(src))
                                except Exception as rollback_error:
                                    raise ValueError("%s；文件补偿回滚失败：%s" % (db_error, rollback_error))
                                raise ValueError(str(db_error))
                            restored.append(e)
                        except Exception as ex:
                            errors.append({"file": e.get("to", ""), "error": str(ex)})
                    done = {id(e) for e in restored}
                    remain = [e for e in entries if id(e) not in done]
                    try:
                        write_archive_entries(remain)
                    except Exception as log_error:
                        errors.append({"file": str(ARCHIVE_LOG), "error": "日志更新失败：%s" % log_error})
                    if restored:
                        with DB_LOCK:
                            tagger_db.log_audit(db(), "undo_archive", batch_id, len(restored))
                self.send_json({"batch_id": batch_id, "restored": restored, "errors": errors})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/resolve_paths":
            try:
                data = self.read_json()
                fmap = archive_path_map()
                mp = {}
                for fp in data.get("files", []):
                    to = fmap.get(fp)
                    if to and not Path(fp).is_file() and Path(to).is_file():
                        mp[fp] = to
                self.send_json({"map": mp})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/state":
            try:
                data = self.read_json()
                ids = [int(x) for x in data.get("ids", [])]
                fields = {k: str(v or "") for k, v in (data.get("fields") or {}).items()
                          if k in ("human_status", "human_rating", "human_note")}
                if not ids or not fields:
                    raise ValueError("empty state update")
                with DB_LOCK:
                    bid = tagger_db.set_state(db(), ids, fields, batch_id=str(data.get("batch_id") or ""),
                                              source="ui")
                    tagger_db.log_audit(db(), "set_state", bid, len(ids))
                    summary = db_summary()
                self.send_json({"batch_id": bid, "summary": summary})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/undo_state":
            try:
                data = self.read_json()
                with DB_LOCK:
                    n = tagger_db.undo_state_batch(db(), str(data.get("batch_id") or ""))
                    tagger_db.log_audit(db(), "undo_state", str(data.get("batch_id") or ""), n)
                    summary = db_summary()
                self.send_json({"undone": n, "summary": summary})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/import_csv":
            try:
                data = self.read_json()
                name = re.sub(r"[^A-Za-z0-9_\-\.]", "_", str(data.get("name") or ""))
                if not name.lower().endswith(".csv"):
                    name = "import_" + time.strftime("%Y%m%d_%H%M%S") + ".csv"
                p = TAG_DIR / name
                p.write_text(str(data.get("text") or ""), encoding="utf-8")
                with DB_LOCK:
                    n = tagger_db.import_csv(db(), p, preserve_human=True, source="import",
                                             archive_root=ARCHIVE_DIR)
                    tagger_db.log_audit(db(), "import_csv", name, n)
                    summary = db_summary()
                self.send_json({"name": name, "rows": n, "summary": summary})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/import_dataset":
            try:
                data = self.read_json()
                src = str(data.get("src") or "")
                if data.get("preview"):
                    scanned = tagger_db.scan_import(src)
                    self.send_json({"images": len(scanned["images"]), "csvs": scanned["csvs"]})
                    return
                name = tagger_db.safe_dataset_name(data.get("name"))
                csvp = str(data.get("csv") or "") or None
                lib = BASE_DIR / "data" / "library" / name
                with DB_LOCK:
                    res = tagger_db.import_dataset(db(), src, name, csv_path=csvp,
                                                   library_dir=lib, copy=bool(data.get("copy", True)))
                    tagger_db.log_audit(db(), "import_dataset", name, res.get("rows", 0))
                    res["summary"] = db_summary()
                self.send_json(res)
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/datasets":
            try:
                data = self.read_json()
                op = str(data.get("op") or "")
                name = str(data.get("name") or "")
                with DB_LOCK:
                    if op == "mark":
                        res = tagger_db.mark_trained(db(), name, int(data.get("trained", 1)),
                                                     note=str(data.get("note") or ""))
                        res["summary"] = db_summary()
                        tagger_db.log_audit(db(), "dataset_mark_trained" if int(data.get("trained", 1))
                                            else "dataset_unmark_trained", name, res.get("changed", 0))
                    elif op == "delete":
                        res = {"deleted": tagger_db.delete_dataset(db(), name), "summary": db_summary()}
                        tagger_db.log_audit(db(), "dataset_delete_records", name, res["deleted"])
                    else:
                        raise ValueError("unknown op")
                self.send_json(res)
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/export_history":
            try:
                data = self.read_json()
                op = str(data.get("op") or "")
                if op == "delete":
                    with DB_LOCK:
                        n = tagger_db.delete_export_record(db(), int(data.get("id", 0)))
                        tagger_db.log_audit(db(), "export_history_delete", str(data.get("id", "")), n)
                    self.send_json({"deleted": n})
                else:
                    raise ValueError("unknown op")
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/export_csv":
            try:
                data = self.read_json()
                name = str(data.get("name") or ("reviewed_" + time.strftime("%Y%m%d_%H%M%S") + ".csv"))
                if not SAFE_NAME.match(name) or not name.lower().endswith(".csv"):
                    raise ValueError("bad csv name")
                names = data.get("datasets") or []
                with DB_LOCK:
                    if names:
                        rows = []
                        for nm in names:
                            rows += tagger_db.query_images(db(), {"dataset": str(nm)})["rows"]
                        scope_label = "datasets:" + ",".join(str(n) for n in names)
                    else:
                        scope = data.get("scope", "filtered")
                        ids = data.get("ids") or []
                        if scope != "all" and ids:
                            rows = tagger_db.query_images(db(), {"ids": ids})["rows"]
                        else:
                            rows = tagger_db.query_images(db(), None if scope == "all" else (data.get("filters") or {}))["rows"]
                        scope_label = str(scope)
                    p = tagger_db.export_csv(db(), TAG_DIR / name, rows=rows)
                    tagger_db.add_export_record(db(), name, scope=scope_label,
                                                filters=data.get("filters") or {}, row_count=len(rows))
                    tagger_db.log_audit(db(), "export_csv", name, len(rows))
                self.send_json({"path": p, "count": len(rows)})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path == "/api/export_index":
            try:
                data = self.read_json() or {}
                with DB_LOCK:
                    scope = str(data.get("scope") or "all")
                    ids = data.get("ids") or []
                    if scope != "all" and ids:
                        rows = tagger_db.query_images(db(), {"ids": ids})["rows"]
                        scope_label = "filtered"
                    else:
                        rows = None if scope == "all" else tagger_db.query_images(
                            db(), data.get("filters") or {})["rows"]
                        scope_label = "all" if scope == "all" else "filtered"
                    paths = tagger_db.export_three_library(db(), BASE_DIR / "data" / "index", rows=rows)
                    lib = tagger_db.three_library(db(), rows=rows)
                    base_rows = len(rows) if rows is not None else db().execute(
                        "SELECT COUNT(*) FROM images").fetchone()[0]
                    tagger_db.log_audit(db(), "export_index", scope_label, base_rows)
                self.send_json({"paths": paths, "counts": {k: len(v) for k, v in lib.items()},
                                "scope": scope_label, "base_rows": base_rows})
            except Exception as e:
                self.send_json({"error": str(e)}, code=400)
            return
        if self.path != "/api/save":
            self.send_bytes(b"not found", code=404)
            return
        try:
            data = self.read_json()
            name = data.get("name", "")
            if not SAFE_NAME.match(name) or not name.lower().endswith(".csv"):
                raise ValueError("bad filename")
            p = TAG_DIR / name
            p.write_text(data["text"], encoding="utf-8")
            self.send_json({"path": str(p)})
        except Exception as e:
            self.send_json({"error": str(e)}, code=400)


def main():
    global LANG, HTML, TAG_DIR, THUMB_DIR, RAW_DIR, ARCHIVE_DIR, ARCHIVE_LOG, DB_CONN, DB_PATH
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh", help="initial UI language")
    args = ap.parse_args()
    LANG = args.lang
    HTML = HTML.replace("%%INIT_LANG%%", args.lang)
    base_data = Path(args.data_dir)
    TAG_DIR = base_data / "tagged"
    THUMB_DIR = base_data / "thumbs"
    RAW_DIR = base_data / "raw"
    ARCHIVE_DIR = base_data / "archived"
    ARCHIVE_LOG = ARCHIVE_DIR / "_archive_log.jsonl"
    for d in (base_data, TAG_DIR, THUMB_DIR, RAW_DIR, ARCHIVE_DIR,
              base_data / "review", base_data / "index", BASE_DIR / "models" / "pixai-tagger-v1.0"):
        d.mkdir(parents=True, exist_ok=True)
    DB_PATH = base_data / "tagger.db"
    DB_CONN = tagger_db.connect(DB_PATH)
    if DB_CONN.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 0:
        tagger_db.migrate(DB_CONN, base_data)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}"
    if LANG == "zh":
        print("复核台地址:", url, flush=True)
        print("CSV 目录:", TAG_DIR, flush=True)
        print("Raw 目录:", RAW_DIR, "归档目录:", ARCHIVE_DIR, flush=True)
        print("GPU 检测:", detect_gpu()["detail"], flush=True)
    else:
        print("Review workbench:", url, flush=True)
        print("CSV dir:", TAG_DIR, flush=True)
        print("Raw dir:", RAW_DIR, "Archive dir:", ARCHIVE_DIR, flush=True)
        print("GPU detect:", detect_gpu()["detail"], flush=True)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
