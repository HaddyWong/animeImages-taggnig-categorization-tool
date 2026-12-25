# ComfyUI Tagger 便携工具包

> English version: [README.md](README.md) · 仓库地址：https://github.com/HaddyWong/animeImages-taggnig-categorization-tool.git

面向二次元 / 动漫游戏角色参考图库的 **批量打标 → 置信度筛选 → 人工复核 → 分级归档** 一体化工具。

它不依赖 ComfyUI 运行时，也不修改已有的 ComfyUI 环境，是一套可整体拷贝到任意 Windows x64 设备、双击即用的便携包。打标模型为 `pixai-labs/pixai-tagger-v1.0`，可对每张图输出 30,877 个 Danbooru 风格标签及逐标签置信度（分 general / character / style / copyright / meta / rating 六类），用于给下游「LLM 生成结构化提示词 → ComfyUI 批量出图」流程准备干净的角色、风格、分级参考库。

---

## 1. 目录结构

```text
animeImages-taggnig-categorization-tool\
├── 启动复核台.bat          双击：打开本地 Web 复核台（中文界面，缺依赖自动安装）
├── start_review.bat       双击：打开本地 Web 复核台（英文界面，缺依赖自动安装）
├── 一键打标.bat            双击：打标 data\raw 并导出 CSV（中文提示，支持拖入文件夹）
├── tag_images.bat         双击：打标 data\raw 并导出 CSV（英文提示，支持拖入文件夹）
├── 安装依赖.bat            双击：从官方渠道下载 Python 与依赖（中文提示）
├── install_deps.bat       双击：从官方渠道下载 Python 与依赖（英文提示）
├── 下载模型权重.bat        双击：从官方渠道拉取 PixAI Tagger 模型权重（中文提示）
├── download_models.bat    双击：从官方渠道拉取 PixAI Tagger 模型权重（英文提示）
├── README.md / README_CN.md   英文 / 中文文档
├── gpu_python.txt.example 手动指定 GPU Python 路径的模板（复制为 gpu_python.txt 使用）
├── .gitignore             排除 Python 运行时、模型权重与图片数据
├── requirements.txt       官方 PyPI 依赖清单（锁定版本）
├── requirements_torch.txt PyTorch 官方 CPU 源依赖清单
├── 回退待复核到raw.bat / rollback_to_raw.bat  双击执行回退（中文 / 英文提示）
├── anime_tagger\           Python 包：具体实现集中在这里
│   ├── review_web.py      本地复核台（Python 标准库 HTTP 服务 + 单页前端）
│   ├── db.py               SQLite 表结构、迁移、状态历史与三库索引
│   ├── tagger.py           打标与置信度筛选实现
│   ├── backfill.py         从归档目录回填人工判定
│   ├── rollback.py         把待复核/失效的归档图退回 raw
│   ├── downloads.py        模型权重下载实现
│   └── constants.py        共享项目路径与图片扩展名
├── review_gui.py / tagger_db.py / tagger_filter.py / backfill_from_archive.py / rollback_to_raw.py / download_models.py
│                          兼容启动入口；原有命令继续可用
├── tests\                  回归测试（只使用临时数据库与目录）
├── tagger_thresholds.json 均衡档阈值配置，可调而不必重跑模型
├── gpu_python.txt         可选：手动指定带 GPU 版 torch 的 Python 路径
├── python\                嵌入式 Python 3.12.10 + site-packages（可分发出去前删掉）
├── models\pixai-tagger-v1.0\  打标模型权重（约 1.9 GB）
└── data\
    ├── raw\               待打标的原始图片放这里
    ├── tagged\            打标 CSV 与人工复核导出的 CSV
    ├── review\            待人工复核清单与 CSV 备份
    ├── index\             导出的三库索引 CSV（角色 / 风格 / 姿势）
    ├── thumbs\            缩略图缓存（自动生成）
    ├── tagger.db          本地 SQLite 数据库（运行数据，不进 git）
    └── archived\          按「时间 → 角色 → 分组 [→ AI 归属]」归档的照片
```

> 所有脚本路径均基于自身所在目录，不含硬编码盘符，整个文件夹可拷到任意 Windows x64 电脑使用。
>
> 新克隆的仓库已通过 `.gitkeep` 自带完整空目录骨架；任意 bat 启动脚本与两个 Python 脚本也会自动补齐缺失的 `data\*` 与 `models\pixai-tagger-v1.0` 目录，无需手动创建（只需自行放入模型权重与待打标图片）。
>
> **支持的图片格式**：`.jpg`、`.jpeg`、`.jfif`、`.png`、`.webp`、`.bmp`、`.tif`、`.tiff`、`.gif`、`.avif`、`.heic`、`.heif`（动态 GIF 只取第一帧）。HEIC/HEIF 解码由 `pillow-heif` 提供，随依赖一起自动安装。

---

## 2. 快速开始

### 2.1 新电脑首次使用（最省事）

1. 把整个 `animeImages-taggnig-categorization-tool` 文件夹拷到目标 Windows x64 机器。
2. 把待处理图片放进 `data\raw`（或直接拖文件夹到 `一键打标.bat` 图标上）。
3. **双击 `一键打标.bat` / `启动复核台.bat`（中文），或 `tag_images.bat` / `start_review.bat`（英文）**。
   - 脚本会检测 `python\python.exe` 和依赖是否齐全；缺失时自动调用 `安装依赖.bat` 或 `install_deps.bat`，从官方渠道下载并按顺序安装，无需手动敲命令。
   - 启动脚本的语言决定控制台提示、复核台初始界面语言以及后台打标日志语言；进入复核台后仍可随时切换语言。
   - 若网络慢或被挡，先开启代理再双击；pip 会自动读取系统代理环境变量。
4. 打标完成后，复核台会自动把新 CSV 导入 `data\tagger.db`，默认显示**所有已打标照片**——未人工复核的在前，再按最近改动排序；无需选择 CSV，CSV 仅作为导入/导出格式。

### 2.2 分发瘦身（可选）

`python\Lib\site-packages` 约 2 GB。若要减小拷贝体积，可以在分发副本中删除该目录，**保留 `python\python.exe` 和 `python312._pth`**；目标机首次双击任一 bat 会自动补齐依赖。也可以连 `python\` 整个删掉，安装脚本会从 `python.org` 下载官方 Python 3.12.10 embeddable 包并配置好 `_pth`。

`models\pixai-tagger-v1.0` 建议随包分发（1.9 GB），避免每台机器重复下载。新克隆 / 瘦身包里，直接**双击 `下载模型权重.bat`（中文）或 `download_models.bat`（英文）**，即可从 Hugging Face 官方源把 `pixai-labs/pixai-tagger-v1.0`（约 1.9 GB）拉取到 `models\pixai-tagger-v1.0\`；脚本会自动建目录、缺 `huggingface_hub` 时补装，并在关键文件齐全时跳过下载。

两个 bat 支持透传参数给 `download_models.py`：

| 用途 | 用法 |
|---|---|
| 走镜像（官方源慢或被挡） | `下载模型权重.bat --mirror` / `download_models.bat --mirror` |
| 重新校验 / 重下 | `下载模型权重.bat --force` / `download_models.bat --force` |
| 进阶：命令行调用 | `python\python.exe download_models.py --lang zh --mirror` |

镜像源为 `https://hf-mirror.com`；也可以自行设置 `HF_ENDPOINT` 环境变量。下载受阻时先开启代理再运行。

### 2.3 手动安装依赖

直接双击 `安装依赖.bat`（中文）或 `install_deps.bat`（英文），它会按顺序执行：

| 步骤 | 官方来源 |
|---|---|
| 1. 嵌入式 Python 3.12.10（缺失时） | `https://www.python.org/ftp/python/3.12.10/` |
| 2. 写入 `python312._pth`（含 `Lib\site-packages`、`import site`） | 本地配置 |
| 3. pip 引导（缺失时） | `https://bootstrap.pypa.io/get-pip.py` |
| 4. CPU 版 torch / torchvision | `https://download.pytorch.org/whl/cpu` |
| 5. 其余依赖 | `https://pypi.org/simple` |
| 6. import 自检 | 打印 torch / transformers / Pillow 版本 |

锁定版本：`torch==2.16.0+cpu`、`torchvision==0.29.2+cpu`、`transformers==5.27.1`、`timm==1.0.32`、`Pillow==13.0.0`、`pillow-heif==1.9.0`、`numpy==2.5.5`、`huggingface_hub==2.8.0`、`safetensors==0.8.0`。

---

## 3. 双击入口（中英双语）

每个功能都有中文与英文两个启动脚本；用哪个脚本启动，就决定控制台提示、Web 端初始语言以及后台打标日志语言。

| 功能 | 中文脚本 | 英文脚本 |
|---|---|---|
| 复核台 | `启动复核台.bat` | `start_review.bat` |
| 批量打标 | `一键打标.bat` | `tag_images.bat` |
| 依赖安装 | `安装依赖.bat` | `install_deps.bat` |
| 模型权重拉取 | `下载模型权重.bat` | `download_models.bat` |

### `一键打标.bat` / `tag_images.bat`

- 默认打标 `data\raw` 下全部图片（递归子目录）；**把任意图片文件夹拖到 bat 图标上**可打标指定目录。
- 无法解码的图片记为 `reject` 并继续处理；模型、GPU 或系统异常会中止整批并返回非零退出码，临时 CSV 会被清理，不会作为成功结果导入。
- 使用便携 Python 的 CPU 版 torch，跨 AMD / NVIDIA 通用，约 10 秒/张。
- 向 `tagger_filter.py` 传 `--lang zh` 或 `--lang en`，输出对应语言的过程日志。
- 输出 `data\tagged\auto_YYYYMMDD_HHMMSS.csv` 与 `review_auto_YYYYMMDD_HHMMSS.csv`。
- 想启用 GPU 加速（通常比 CPU 快数倍），见第 7 节的命令行方式。

### `启动复核台.bat` / `start_review.bat`

- 以 `--lang zh` / `--lang en` 启动本地 Web 服务 `http://127.0.0.1:8765` 并自动打开浏览器。
- 端口被占用说明已有实例在运行，直接用现有浏览器页面即可；如需换端口：

```bash
python\python.exe review_gui.py --port 8766 --lang en
```

### `安装依赖.bat` / `install_deps.bat`

- 单独运行用于修复环境或手动重装；幂等，已满足的依赖会跳过。
- 被另两个启动脚本自动调用时带 `/auto` 参数，成功后不暂停直接继续。

### `下载模型权重.bat` / `download_models.bat`

- 通过 `download_models.py` 拉取 `pixai-labs/pixai-tagger-v1.0` 到 `models\pixai-tagger-v1.0\`；幂等，文件齐全时跳过。
- 只依赖 `huggingface_hub`（缺失时自动从官方 PyPI 补装），不必为了下权重先装体积更大的 CPU 版 torch。
- 支持透传 `--mirror`、`--force` 等参数（`下载模型权重.bat --mirror`）。

---

## 4. 打标脚本 `tagger_filter.py`

### 命令行用法

```bash
python\python.exe tagger_filter.py \
  --input "data\raw" \
  --out "data\tagged\my_batch.csv" \
  --thresholds "tagger_thresholds.json" \
  --device cpu
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--input` | 图片目录（递归） |
| `--out` | 输出 CSV 路径；不填则按时间戳生成 |
| `--review` | 复核清单 CSV 路径；默认 `data\review\review_<out名>` |
| `--model` | 模型路径；默认 `models/pixai-tagger-v1.0` |
| `--thresholds` | 阈值 JSON；默认包内 `tagger_thresholds.json` |
| `--device` | `cpu`（默认）或 `cuda`（AMD ROCm / NVIDIA CUDA 均走 cuda） |
| `--min-score` | 标签原始分数下限，默认 `0.05`；`meta` 类内部单独降到 `0.001` 以稳定抽取 AI 信号 |
| `--limit N` | 只处理前 N 张（试跑用） |
| `--lang` | 控制台输出语言：`zh`（默认）或 `en` |
| `--inspect` | 只打印单张分类别标签统计，不写 CSV |

### 均衡档阈值（`tagger_thresholds.json`）

PixAI v1.0 官方默认阈值偏召回（如 character 0.27），用于数据筛选需提高：

| 项 | 值 | 作用 |
|---|---:|---|
| `general` | 0.35 | 通用标签过线数 ≥ `min_general_tags`（5） |
| `character` | 0.75 | 具名角色高置信线 |
| `character_recall` | 0.27 | 候选角色召回线；前二名差 < `runner_up_margin`(0.10) 判 `ambiguous_character` |
| `rating` | 0.41 | rating 头至少一类达成共识 |
| `style` / `copyright` / `meta` | 0.30 / 0.50 / 0.20 | 仅记录，不作硬门槛（这两头在插画上较稀疏） |

自动判定 `status`：
- `auto_accept`：通用标签 ≥5、具名角色 ≥0.75、rating 共识 ≥0.41、无角色歧义
- `review`：缺少上述任一项，但并非明显无效图
- `reject`：通用标签 <2 且无高置信角色（多为损坏文件、非二次元或严重裁切）

`reasons` 列给出具体原因：`few_general_tags`、`no_high_conf_character`、`ambiguous_character`、`no_rating_consensus`。

### CSV 字段

| 字段 | 含义 |
|---|---|
| `file` | 图片绝对路径 |
| `status` / `reasons` | 自动判定与未过线原因 |
| `top_character` / `char_score` | 最高置信具名角色及其分数 |
| `runner_up_character` / `runner_up_score` | 第二名角色与分数（用于判歧义） |
| `top_style` / `style_score` | 风格标签与分数 |
| `rating` / `rating_score` | 当前生效的 Danbooru 分级 `rating:s` / `rating:q` / `rating:e` 与模型最高类分数 |
| `human_rating` | 复核导出时追加的人工修正分级；一旦设置，`rating` 同步采用该值，并用于筛选与归档 |
| `general_tag_count` / `general_tags` | 过线通用标签数与列表（`\|` 分隔） |
| `style_tags` / `copyright_tags` / `character_candidates` | 风格 / 作品 IP / 角色候选列表 |
| `ai_generated_score` / `ai_assisted_score` / `official_art_score` / `photo_medium_score` | meta 头 AI 相关弱信号分数 |
| `ai_signal` | `high_ai` / `likely_ai` / `ai_assisted` / `none` |
| `raw_scores` | 六类标签各自前若干名的完整 JSON 分数 |
| `human_status` / `human_note` | 复核台导出时追加的人工判定与备注 |
| `original_file` | 执行归档后追加，记录归档前的原始路径 |

---

## 5. 人工复核台 `review_gui.py`

### 语言切换（i18n）

`anime_tagger/review_web.py` 内置完整中英字典 `I18N`，覆盖全部按钮、筛选器、卡片字段、分级判定、弹窗与提示文案。启动脚本通过 `--lang zh|en` 指定初始语言；页面顶部的 **Language / 语言** 下拉可随时即时切换，并保存在浏览器 `localStorage`。后台打标日志也跟随当前语言。归档目录名（`通过/待定/剔除`、`AI生成_高置信` 等）保持固定，不会因界面语言变化而把已有归档拆散。

### SQLite 状态管理

`data\tagger.db` 是路径、自动打标、人工判定、变更历史与归档记录的唯一真相源。它是**本机运行数据，不进 git**（`.gitignore` 忽略 `data/**` 但保留 `.gitkeep` 骨架），表结构与迁移代码位于 `anime_tagger/db.py`；跨设备同步可整体拷贝 `data\` 目录或用 CSV 导入导出。

- **默认视图**：不引用 CSV、无任何筛选时显示**全部已打标照片**，排序为「未人工复核在前，再按 `updated_at DESC`」。
- **三层状态**：自动层（`status`、`rating`、AI 信号、标签）重打标时刷新；人工层（`human_status`、`human_rating`、`human_note`）优先级最高，重打标不覆盖；生命周期层（`file`、`original_file`、`archived`、`archive_group`）。
- **历史与撤销**：每次人工状态变更写入 `state_history` 并使用唯一批次号；撤销只接受 `source='ui'` 的人工状态批次，若图片之后又有新修改则拒绝覆盖。归档按条记录日志并在数据库失败时补偿，部分撤销只更新实际恢复成功的文件。
- **迁移**：空库首次启动自动执行 `tagger_db.migrate()`，导入 `data\tagged\*.csv` 与 `data\archived\_archive_log.jsonl`，按日志把旧 raw 路径归一到归档路径，并按归档目录「通过/待定/剔除」回填 `human_status`。也可手动运行 `python\python.exe tagger_db.py`。
- **CSV 交换格式**：「选择 CSV」、拖拽 CSV 或「导入服务器 CSV」都会把行写入 SQLite（冲突时保留已有人工字段）；「导出复核 CSV」从当前筛选或全库写回 `data\tagged\reviewed_<时间戳>.csv`。

### 代码架构与测试

根目录 `.py` 文件只保留兼容启动入口，具体实现集中在 `anime_tagger` 包，回归测试位于 `tests`，原有启动命令不变。运行全部测试：

```bash
python\python.exe -m unittest discover -s tests -v
```

测试只使用临时 SQLite 数据库和图片目录，不会修改 `data\tagger.db` 或真实图片。

### 筛选器（可叠加）

| 筛选器 | 选项 |
|---|---|
| 自动判定 | 全部 / 自动：通过 / 自动：待复核 / 自动：剔除（筛 `status` 列） |
| 人工复核 | 全部 / 人工：未复核 / 人工：通过 / 人工：待定 / 人工：剔除（筛 `human_status` 列） |
| 分级 | 全部 / `rating:s`（安全） / `rating:q`（存疑） / `rating:e`（露骨），中英均本地化；按**生效分级**筛选（含人工修正） |
| 分级判定 | 全部 / 合理 / 需留意 / 边界冲突 / 无分数 |
| AI 信号 | 全部 / 高置信 AI / 疑似 AI / 疑似辅助 / 无信号 |
| 归档状态 | 全部 / **未归档** / 已归档（筛 `archived`） |
| 关键词 | 匹配文件名、角色、标签、原因、备注、归档分组 |

典型复核队列：**自动：待复核 + 人工：未复核 + 未归档**。

### 三库索引（阶段 4）

`image_tags` 按类别存储标签与置信度，支持快速 SQL 检索与共现统计。点「导出三库索引」生成 `data\index\index_character.csv`、`index_style.csv`、`index_pose.csv`（角色 / 风格+IP / 姿势+构图锚点），供主线提示词路由使用。

### 人工修改分级（i18n）

每张卡片与大图弹窗底部均有「人工分级」行：`s / q / e` 三个按钮 +「恢复自动」。点击后写入 `human_rating` 并同步更新生效的 `rating`（卡片上会显示「人工分级」标记）；分级合理性一栏仍展示模型原始 s/q/e 分数供对照。「打标导出」页的批量工具条还提供「批量设置人工分级」下拉 +「应用分级」按钮，仅作用于本页当前筛选。分级筛选选项、按钮、提示文案与统计栏计数在中英双语下均已本地化；分级修改与人工状态一样支持撤销。

### 卡片信息

每张卡片显示缩略图、左上自动判定徽标、右上人工判定徽标（白框区分）、文件名、角色与分数、生效分级与 s/q/e 三档原始分数、分级合理性一句话判定、AI 生成/辅助/照片三项分数与徽标、IP、通用标签、未过线原因及人工分级按钮。缩略图由服务端生成并缓存在 `data\thumbs\`，不卡浏览器。

### 分级合理性判定规则

PixAI 的 `rating` 三档是**独立概率，不要求和为 1**，因此 e 与 q 同时偏高是正常的。判定按「最高分 − 第二名」的差值 + Danbooru 语义标签核对：

| 判定 | 规则 |
|---|---|
| 合理 | 最高分 ≥0.41、领先第二名 ≥0.30、与标签一致 |
| 接近边界 | 差值 0.10–0.30，建议扫一眼 |
| 边界存疑 | 差值 <0.10，必须看原图定档 |
| 与标签冲突 | 模型判 q/s，但标签含确定性器官/性行为词（如 `pussy`、`penis`、`anus`、`cum`、`completely_nude`） |
| 缺少 e 标签 | 模型判 e，但无 e 强标签，可能误升档 |
| 低置信 | 最高分 <0.41 |
| 无分数 | 损坏文件等 |

q/e 分界线的本质是**是否直接可见性器官或露骨性行为**，而不是「有没有露点」；`nipples` + `micro_bikini` 通常仍属 q。标签也可能假阳性，最终以看图为准。

### AI 生成信号（弱参考，非鉴伪结论）

`meta` 头中 `ai-generated`、`ai-assisted`、`official_art`、`photo_(medium)` 的完整概率被抽成独立列：

- `ai-generated ≥0.80` → `high_ai`（高置信 AI 生成）
- `ai-generated ≥0.50` → `likely_ai`（疑似 AI 生成）
- `ai-assisted ≥0.50` 或 `≥0.25 且 ai-generated ≥0.20` → `ai_assisted`（疑似 AI 辅助）
- 其余 → `none`

这些标签源于 Danbooru 社区人工标注，对 SDXL / Flux / Qwen-Image 等新生成器泛化有限，**只用于来源分层与粗筛，不参与自动剔除或归档判定**。另：ComfyUI / SD 常见的 `parameters` 元数据在转存 JPG 时通常已丢失，不能依赖元数据指纹。旧 CSV 没有独立列时，复核台会自动从 `raw_scores.meta` 兜底读取。

### 一键标记与快捷键

- 「打标导出」页导出范围预览的每张卡片底部：「通过 / 待定 / 剔除」与分级 s/q/e/↺；预览上方还有批量标记条。
- 「打标导出」页筛选条下方的批量工具条（仅作用于本页当前筛选）：**全部通过 (A)**、**全部剔除 (D)**、**清除人工标记**、**撤销上次批量**（最多 20 步）与批量分级。相册管理页不再提供批量操作。
- 在「打标导出」页点缩略图进大图弹窗：右侧有「通过 / 待定 / 剔除」与分级覆盖按钮，以及「分级合理性」比例条和「AI 生成信号」明细；支持 **A/1 通过、S/2 待定、D/3 剔除、←/→ 切图、Esc 关闭**，标记后自动跳下一张，适合连续刷图。相册管理页的弹窗只查看大图与详情。

### 导出

先用导出范围下拉选「导出当前筛选」（默认，只导出当前展示的行）或「导出全部记录」，再点「导出复核 CSV」从 SQLite 写回 `data\tagged\reviewed_<时间戳>.csv`，保留全部列并包含 `human_status`、`human_note`、`human_rating`、`original_file`、`archive_group`。存在人工修正分级时，导出的 `rating` 保留自动原判、`human_rating` 存人工值，重新导入后「恢复自动」仍可用；点「打开导出目录」直接弹出文件夹。

---

## 6. raw 打标与按目录归档

复核台把「打标 → 复核 → 归档」串成闭环。

### 打标 raw

- 显示 `raw 待处理 N 张`；点 **「打标 raw 并载入」** 在后台调用 `tagger_filter.py`，实时显示进度，完成后自动生成 `auto_时间戳.csv` 并载入。
- 检测到可用 GPU 时显示「ROCm GPU 加速」或「CUDA GPU 加速」复选（默认勾选）；换到没有 GPU 环境的机器时自动隐藏，走便携 CPU。
- 点「重检测 GPU」可热重载探测结果，无需重启服务。

### 归档路径

```text
data\archived\<时间>\<角色>\<分组>[\<AI 归属>]\<文件名>
```

| 层级 | 选项 |
|---|---|
| 时间 | 日期 `YYYY-MM-DD` 或批次 `YYYYMMDD_HHMM` |
| 角色 | 取 `top_character`，清洗非法字符，空值归 `unknown` |
| 分组 | `分组=人工判定`（通过/待定/剔除，默认）、`分组=分级 s/q/e`（s_safe/q_questionable/e_explicit，遵循人工修正分级）、`分组=自动判定`（自动通过/自动待复核/自动剔除） |
| AI 归属（可选） | 勾选「区分 AI 生成」后追加第四层：`AI生成_高置信` / `AI生成_疑似` / `AI辅助` / `非AI_无信号` |

- 默认**只归档已人工复核**的图；勾选「含未复核」后可按分级把 raw 全部归位。
- **归档层级自选顺序**：「归档层级」四个下拉可从 时间 / 角色 / 人工判定 / 分级 s-q-e / 自动判定 / AI 生成 中任选组合与顺序（默认 时间→角色→人工判定，与旧版路径一致；重复项自动忽略，文件名始终在最后）。「预览归档」按当前层级展示目标目录。注意 `backfill_from_archive.py` 仍假定 时间→角色→分组 的旧布局，自定义层级后请改用 CSV 导入回填人工判定。
- 「预览归档」先列出每个目标目录各多少张，确认后点「执行归档」；同名文件自动加 `_1` 避让，不覆盖。
- **归档范围**：归档工具条位于「打标导出」页的「更多工具」里，执行前可选「全部记录」（默认）或「当前筛选」（跟随该页独立筛选 `tagxShown`），预览与执行采用同一范围；已归档的行自动跳过，预览会显示「另有 N 张已归档跳过」，后端也会拒绝源文件位于归档目录的移动请求。
- 「撤销上次归档」按批次原路移回；每次移动写入 `data\archived\_archive_log.jsonl` 便于追溯，刷新页面后仍能撤销日志中的最新批次。
- 归档按条记录日志，并以逐条 SQLite 事务更新 `file` / `original_file` / `archived` / `archive_group`；数据库提交失败时补偿回滚文件与日志。兼容日志保留为 `data\archived\_archive_log.jsonl`。部分撤销只更新实际恢复成功的文件，失败记录的磁盘、数据库和日志保持对应。若某张图确实缺失，卡片会显示「图片缺失」而不是空白缩略图。

两种典型用法：
1. **人工复核后归档**：打标 raw → 筛「人工：未复核」逐张或一键通过/剔除 → 执行归档（默认按人工判定分组）。
2. **只按分级快速归档**：打标 raw → 分组选「分级 s/q/e」、勾「含未复核」（可再勾「区分 AI 生成」）→ 执行归档。

### 对归档图整批重打并回填人工判定

`tagger_filter.py --input` 接受任意目录，因此无需把图片搬回 `raw`，可直接对归档目录重打生成一份完整 CSV：

```bash
"<GPU Python 路径>\python.exe" tagger_filter.py ^
  --input "data\archived" --out "data\tagged\all_archived.csv" --device cuda
python\python.exe backfill_from_archive.py --csv "data\tagged\all_archived.csv"
```

`backfill_from_archive.py` 按 `<时间>\<角色>\<分组>[/<AI归属>]\<文件名>` 回填 `human_status`（通过/待定/剔除 → pass/review/reject），通过 `_archive_log.jsonl` 从旧 CSV 继承 `human_rating` 与 `human_note`，并追加 `archive_group` 列。脚本幂等，首次运行会把原 CSV 备份到 `data\review\<原名>_pre_backfill.csv`。

### 外部数据导入与训练版本管理

「打标导出」页工具条右侧提供「导入外部数据」与「批次管理」，把别人打好标的数据合入自己的库并做训练溯源：

- **导入外部数据**：填图片文件夹路径（可选填打标 CSV），图片**复制**到 `data\library\<批次名>\`（原文件不动），按批次名入库。重复导入时会按文件内容哈希复用已有副本，不再生成重复图片。CSV 路径优先按绝对路径或相对源目录的完整路径匹配；只有文件名唯一时才允许裸文件名兜底，同名歧义会中止导入。CSV 支持两种格式：本工具的 28 列格式（无损还原），或 Danbooru 风格 `file, tags[, rating]`（tags 按逗号/分号拆分，rating 映射 s/q/e）；CSV 没覆盖到的图片也会入库，供之后统一打标。导入失败会回滚数据库并清理本次新增副本。
- **二次确认**：导出（复核 CSV / 三库索引 / 批次合并导出）与归档执行前也会弹确认框并显示影响条数。
- **首屏默认收起**：两页照片墙都默认收起，用工具条上的**小图标按钮**（图片 logo）一键展开/收起，状态记忆；进阶工具条（批量 + 归档）也默认收起，由打标导出页的「更多工具 / 收起工具」控制。筛选条保持可见，保证打开就能筛选照片。顶部「隐藏工具栏」两页通用，折叠全部筛选/进阶工具条与 chips，只留顶栏和常用按钮；状态持久化，语言切换后按钮文案仍正确。
- **深浅主题**：顶栏月亮 / 太阳按钮切换深色（默认）与浅色主题，选择保存在浏览器 `localStorage`。
- **视觉层次**：品牌区 + SVG 导航图标、毛玻璃顶栏、卡片化分区工具条、统一的圆角/阴影/强调色渐变，工具条与照片墙之间留出明确呼吸空间。
- **四页面布局**：相册管理（首页：基础筛选、照片查看、归档状态）、打标导出（完整独立筛选、raw 打标/GPU、就地标记、批量复核、归档执行、导出 CSV/三库索引、导入外部数据、批次管理）、历史管理、审计日志，由左侧导航栏切换，切换带淡入动效。
- **导航侧边栏**：支持「详细 / 仅图标」两种模式（顶部「»/«」切换并记忆），展开时左缘可拖动调宽（150–380px，宽度记忆）。
- **动效**：视图切换淡入上移、面板滑入、按钮/卡片过渡与按压缩放、卡片悬停浮起、弹窗淡入；遵循系统「减少动态效果」偏好。
- **详情弹窗**：固定占屏幕约 88%，图片自适应填充；「打标导出」页弹窗右侧操作按钮（分级/通过/待定/剔除/翻页）位置固定，逐张复核时鼠标不用移动；相册管理页弹窗只查看大图与详情。
- **面板关闭**：归档预览、导入数据、批次管理、导出历史、审计日志等面板的「关闭」按钮固定在面板顶部右侧，随时可见，Esc 也可关闭。
- **二次确认**：全部批量操作（全部通过 / 全部剔除 / 应用分级 / 清除人工标记 / 批次标记已训练）执行前都会弹确认框并显示影响张数；误操作可用「撤销上次批量」恢复。
- **筛选颗粒度**：分级支持「无分级」；新增 general 标签数量区间（≥ / ≤）与更新日期范围（起 / 止）筛选，导出「当前筛选」同样生效。打标导出页的独立筛选条覆盖文件名/角色/标签搜索、自动判定、人工状态、分级、分级判定、AI 信号、归档、训练状态、批次与上述区间。日期输入为语言无关的 `YYYY-MM-DD` 文本（也接受 `YYYY/MM/DD`），中英文界面都不会出现系统区域带来的「年/月/日」。
- **审计日志**：所有关键操作（状态变更、批量、撤销、归档、撤销归档、打标、CSV 导入、外部批次导入、批次标记/删除、导出、删除导出记录）均写入 SQLite `audit_log` 表，界面右上「审计日志」可查看最近 300 条。
- **导出历史**：每次导出自动记录到 SQLite `export_history` 表（文件名、范围、筛选条件、行数、时间），「导出历史」弹窗可查看与删除记录（只删记录，不删 CSV 文件）。
- **批次管理**：每个批次显示来源、图片数、已训练数与训练状态；可「标记已训练 / 撤销标记 / 删除记录」。删除只移除该批次的数据库记录，磁盘图片与 CSV 全部保留；`own`（本地原始数据）批次可标记已训练/撤销，但不能删除，也不能作为导入批次名。
- **训练剔除**：标记为「已训练」后，在打标导出页筛选栏选「训练状态：未训练」即可把这批从导出范围中剔除，导出与批量操作都跟随本页筛选，不会重复拿同一批数据去训练。
- **合并导出**：批次管理里勾选批次（own 默认勾选）→「合并导出勾选批次」，把自己的图与外部批次合并成一份 CSV（新增 `dataset`、`trained` 两列；旧 CSV 缺这两列时导入自动按 `own` / 未训练处理，向后兼容）。

### 相册管理 / 打标导出的职责划分（两页都有照片）

两页**各有一套完全独立的筛选状态**（`photoFilters` / `tagxFilters`），互不读写对方控件。职责按图片生命周期切开：

| 页面 | 数据对象 | 归属功能 | 照片墙 |
|---|---|---|---|
| 相册管理 | 已入库（SQLite / CSV）图片 | **只做三件事**：按本页条件筛选、查看照片与详情信息、查看是否已归档（归档状态筛选）。不含打标、批量、导出与归档执行 | 完整卡片墙（本页筛选），纯查看；点开是大图与详情，无标记按钮 |
| 打标导出 | 入库前 raw + 出库导出范围 | **完整独立筛选**（含训练状态与批次）、快捷范围、raw 打标/GPU、卡片就地人工判定与分级、批量复核、**执行归档 / 撤销归档**、导入外部数据、批次管理与训练标记、导出 CSV/三库索引 | 紧凑照片墙，默认「导出范围预览」，可切「待打标 raw」；预览卡片可直接人工判定与分级 |

- **归档执行归属打标导出页**：归档工具条（预览归档 / 执行归档 / 撤销上次归档 / 归档层级）在「更多工具」里，「当前筛选」范围跟随**打标页**的筛选结果（`tagxShown`）。相册管理页只保留归档状态筛选与查看，不执行搬动。
- **归档幂等**：已在归档目录里的图不会再次执行归档。`archivePlan()` 跳过 `archived=1` 的行并在预览里显示「另有 N 张已归档跳过」，后端 `/api/archive` 还有一道目录边界守卫；避免旧行为把文件重命名成 `_1` 或在不同归档层级间反复搬动、污染归档日志。
- **筛选独立、完整且联动**：两页控件各自读写，改相册页搜索不会改变打标页的预览与导出范围。打标页覆盖文件名 / 角色 / 标签 / IP / 状态搜索、自动判定、人工状态、分级、分级判定、AI 信号、归档状态、训练状态、批次、标签数区间与日期区间；「生效筛选」chips、「清除筛选」、「快捷范围」（拉取未打标 / 只看待定 / 只看剔除）与批量标记条**都并入同一条筛选栏**，与入库/打标栏的「待打标 raw / 导出范围预览」切换、统计、导出范围、预览墙和导出 ids 全部联动。切到「导出全部记录」时会明确标注筛选不生效、禁用快捷范围。
- **不用点开详情就能处理**：预览卡片自带判定三键（通过 / 待定 / 剔除）与分级 s/q/e/↺，点了就地生效、无需打开弹窗；批量标记条、详情弹窗（含 A/S/D 快捷键）与批量复核工具条都在本页，全部走同一个 `applyState`，按图片 id 定位而非数组下标。相册管理页的卡片与弹窗回归纯查看。
- **栏位不再单列**：照片预览不再独占一条栏，入口是工具条上的小 logo 按钮；预览源切换（待打标 raw / 导出范围预览）与入库 / 打标控件同栏。两页照片墙、进阶工具条默认收起，状态记忆。
- **raw 未入库不可标记**：raw 队列的照片尚未进数据库，点开只能看大图与翻页，弹窗会提示先执行「打标 raw 并载入」；完成后自动切到导出范围预览。
- **导出所见即所得**：「导出当前筛选」按页面实际显示的图片 id 交给后端导出；预览顺序稳定（标记后不跳位），该顺序同时用于详情弹窗、批量标记与导出的 ids。

数据库 schema 升级到 v2：新增 `datasets` 表与 `images.dataset` / `images.trained` 列，老库首次连接自动迁移，原有数据全部归入 `own` 批次、训练状态为未训练。

### 把「打标不完全」的归档图退回 raw 人工处理

已自动通过（`status=auto_accept`）的图片不用重复打标；只需要重判时，双击 `回退待复核到raw.bat`（英文：`rollback_to_raw.bat`），或命令行执行：

```bash
python\python.exe rollback_to_raw.py --scope review --lang zh        # 预览，不动文件
python\python.exe rollback_to_raw.py --apply --scope review --lang zh # 执行
```

默认 `review` 口径选出 `status=review`、路径失效或 `human_status` 为空的归档图，**移动**（不删除）到 `data\raw`，并同步更新 SQLite（`archived=0`、`human_status=''`、记录 `state_history`）、`_archive_log.jsonl` 与 `data\tagged\all_archived.csv`。`--scope broken` 只挑路径失效/未人工复核，`--scope all` 退回全部归档图。随后在复核台筛「未归档 / 人工：未复核」逐张人工判定即可，无需重新自动打标。

---

## 7. GPU 加速与跨设备

便携 Python 自带 CPU 版 torch（约 10 秒/张，跨 AMD / NVIDIA 通用）。若目标机器已有带 GPU 版 torch 的 ComfyUI 环境，复核台会自动探测并复用它，无需往便携包塞几 GB 的 CUDA / ROCm wheel：

1. 便携包根目录 `gpu_python.txt`（手填 Python 完整路径，最高优先级）
2. 环境变量 `TAGGER_GPU_PYTHON`
3. 扫描各盘符根目录及常见一级目录（如 `ai`、`Apps`、`Software`、`Tools`）下的常见路径：`StabilityMatrix\Data\Packages\ComfyUI\venv\Scripts\python.exe`、`ComfyUI\venv\Scripts\python.exe`、`ComfyUI_windows_portable\python_embeded\python.exe`
4. 便携 Python 自身

对每个候选实测 `torch.cuda.is_available()`，再以 `torch.version.hip` 区分后端：有 HIP → AMD ROCm，无 HIP → NVIDIA CUDA。两者统一走 `--device cuda`。加速幅度取决于显卡型号与驱动，首次运行可能有一次性的驱动/内核初始化开销。

命令行直接调用 GPU 示例（把解释器路径换成你自己机器上带 GPU 版 torch 的 Python）：

```bash
"<GPU_Python 路径>\python.exe" tagger_filter.py \
  --input "data\raw" \
  --device cuda
```

> `gpu_python.txt` 含个人机器的绝对路径，**不要提交到 git**；仓库中提供的是 `gpu_python.txt.example`。

---

## 8. 常见问题

| 问题 | 处理 |
|---|---|
| 双击 bat 后闪退或报 `ModuleNotFoundError` | 先运行 `安装依赖.bat`；检查网络/代理 |
| 端口 8765 被占用 | 已有复核台实例在运行，直接刷新浏览器；或 `--port 8766` 换端口 |
| 改完代码页面没更新 | Windows 上可能多个 Python 进程同时监听 8765；按任务管理器结束旧 `python.exe` 后重启 |
| 卡片显示「无分数」 | 图片损坏（如扩展名与真实格式不符）或解码失败，需剔除 |
| 角色大量 `unknown` / `no_high_conf_character` | 裁切、遮挡、低清导致具名角色置信度不足，用人工复核或后续 CCIP 同角色聚类补齐 |
| 分级 q/e 拿不准 | 用「分级判定=边界冲突」筛出，按 `\|e−q\|` 差值与语义标签核对，最终看图定档 |
| HEIC / AVIF 图片被跳过 | 确认已安装 `pillow-heif`（重跑 `安装依赖.bat` / `install_deps.bat`）；支持格式见第 1 节 |
| 是否需要重启 ComfyUI | 不需要。本工具是独立 Python 预处理流程，不注册 ComfyUI 节点、不修改已有 ComfyUI 环境 |

---

## 9. 与下游流程的衔接

本工具产出的是可直接用于提示词工程的干净数据：

- `top_character` + `character_candidates` → 角色锚点库 `character_id`
- `general_tags` + `style_tags` + `copyright_tags` → 风格簇与 Danbooru 标签锚点
- `rating` / `nsfw_level` → NSFW 三档（s→1、q→2、e→3）提示词与负面词路由
- `human_status=pass` + 归档目录 → 供多模态 qwen4-35b-a3b 做语义复核、生成自然语言 caption，以及未来按风格簇训练专属 LoRA

建议先用现有数据跑通「打标 → 复核 → 归档」，确认 `tagger_thresholds.json` 口径后再扩充到 120–150 张（4–5 个风格簇 × 25–30 张）。
