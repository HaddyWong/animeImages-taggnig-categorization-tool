# ComfyUI Tagger 便携工具包

> 英文文档：[README.md](README.md) · 仓库：https://github.com/HaddyWong/animeImages-taggnig-categorization-tool.git

面向二次元 / 动漫游戏角色参考图库的 **批量打标 → 置信度筛选 → 人工复核 → 分级归档 → 导出** 一体化工具。

它不依赖 ComfyUI 运行时，也不修改已有 ComfyUI 环境；整个目录可拷贝到任意 Windows x64 机器双击使用。打标模型为 `pixai-labs/pixai-tagger-v1.0`，对每张图输出 30,877 个 Danbooru 风格标签及逐标签置信度（general / character / style / copyright / meta / rating 六类），用于为下游「结构化提示词 → ComfyUI 批量出图」准备干净的角色、风格与分级参考库。

## 特性

- **零配置便携**：自带嵌入式 Python 3.12.10 与锁定依赖，全部来自官方渠道；缺失时 bat 自动安装。
- **人工复核台**：本地 HTTP 服务 + 单页前端，中英双语，深浅主题，卡片就地判定与分级，无需逐张打开详情。
- **SQLite 唯一真相源**：`data\tagger.db` 统一保存路径、自动打标、人工判定、变更历史、归档记录、批次与导出历史；CSV 仅作交换格式。
- **所见即所得导出**：复核 CSV 与三库索引都跟随「导出当前筛选 / 导出全部记录」，预览、批量、导出共用同一 id 顺序。
- **数据安全**：解码失败与模型异常分流；导入路径歧义中止并回滚；内容哈希去重；归档逐条事务与失败补偿；人工状态撤销防串类型与覆盖。

---

## 1. 目录结构

```text
animeImages-taggnig-categorization-tool\
├── 启动复核台.bat / start_review.bat         双击：打开本地 Web 复核台（中文 / 英文）
├── 一键打标.bat / tag_images.bat             双击：打标 data\raw 或拖入的文件夹
├── 安装依赖.bat / install_deps.bat           双击：从官方渠道安装 Python 与依赖
├── 下载模型权重.bat / download_models.bat    双击：拉取 PixAI Tagger 模型权重
├── 安装GPU依赖.bat / install_gpu_deps.bat  双击：检测显卡并下载对应驱动依赖与 GPU 版 torch
├── 回退待复核到raw.bat / rollback_to_raw.bat 双击：把待复核 / 失效的归档图退回 raw
├── anime_tagger\                            实现包
│   ├── review_web.py       HTTP 路由与单页前端（CSS/HTML/JS 内嵌）
│   ├── db.py               SQLite 表结构、迁移、查询、归档、导出与三库索引
│   ├── tagger.py           打标推理与置信度筛选
│   ├── backfill.py         从归档目录回填人工判定
│   ├── rollback.py         把待复核 / 失效归档图退回 raw
│   ├── downloads.py        模型权重下载（支持 --mirror / --force）
│   ├── gpu_setup.py        显卡 / 驱动依赖检测与 GPU 运行时安装
│   └── constants.py        共享路径与图片扩展名
├── review_gui.py / tagger_db.py / tagger_filter.py
├── backfill_from_archive.py / rollback_to_raw.py / download_models.py / gpu_setup.py
│                           薄兼容入口，原有命令继续可用
├── tests\                  回归测试（只用临时数据库与临时图片）
├── tagger_thresholds.json  均衡档阈值配置
├── gpu_python.txt.example  GPU Python 路径模板（复制为 gpu_python.txt 生效）
├── requirements.txt / requirements_torch.txt  锁定版本依赖
├── README.md / README_CN.md   英文 / 中文文档
├── python\                嵌入式 Python 3.12.10 + site-packages（CPU 模式，不进 git）
├── python_gpu\            独立 GPU 版 Python 环境（按需安装，不进 git）
├── downloads\             驱动安装包与引导脚本下载目录（不进 git）
├── models\pixai-tagger-v1.0\  模型权重（约 1.9 GB，不进 git）
└── data\
    ├── raw\               待打标原始图片
    ├── tagged\            自动打标 CSV 与人工复核导出 CSV
    ├── review\            待人工复核清单与 CSV 备份
    ├── index\             三库索引 CSV（角色 / 风格 / 姿势）
    ├── thumbs\            420px JPEG 缩略图缓存（按路径 md5 缓存）
    ├── tagger.db          本地 SQLite 数据库（不进 git）
    └── archived\          按层级归档的照片 + _archive_log.jsonl
```

脚本路径基于自身所在目录，无硬编码盘符，整个文件夹可整体搬迁。新克隆仓库通过 `.gitkeep` 自带空目录骨架，任意 bat 也会自动补齐缺失目录。支持的图片格式：`.jpg`、`.jpeg`、`.jfif`、`.png`、`.webp`、`.bmp`、`.tif`、`.tiff`、`.gif`、`.avif`、`.heic`、`.heif`（动态 GIF 取第一帧；HEIC/HEIF 由 `pillow-heif` 解码）。

---

## 2. 快速开始

### 2.1 新电脑首次使用

1. 把整个文件夹拷到目标 Windows x64 机器，把待处理图片放进 `data\raw`（或把文件夹拖到 `一键打标.bat` 图标上）。
2. 双击 `一键打标.bat`（中文）或 `tag_images.bat`（英文）。脚本会检测 `python\python.exe` 与依赖，缺失时自动调用安装脚本从官方渠道下载。
3. 若网络慢或被阻断，先开启系统代理再运行，pip 会自动读取 `HTTP_PROXY` / `HTTPS_PROXY`。
4. 打标完成后双击 `启动复核台.bat`（中文）或 `start_review.bat`（英文），浏览器打开 `http://127.0.0.1:8765`。新 CSV 会自动导入 `data\tagger.db`，默认显示所有已入库记录（未人工复核在前，再按最近改动排序）；无需手动选择 CSV。

启动脚本的语言决定控制台提示、复核台初始界面语言与后台打标日志语言；进入复核台后可在顶部随时切换。

### 2.2 模型权重

新克隆或瘦身包内没有权重，双击 `下载模型权重.bat`（中文）/ `download_models.bat`（英文），从 `pixai-labs/pixai-tagger-v1.0` 拉取约 1.9 GB 到 `models\pixai-tagger-v1.0\`；关键文件齐全时自动跳过。该脚本只依赖 `huggingface_hub`（缺失时自动补装），不必为了下权重先装 CPU 版 torch。

| 用途 | 用法 |
|---|---|
| 走镜像（官方源慢或被挡） | `下载模型权重.bat --mirror` |
| 重新校验 / 重下 | `下载模型权重.bat --force` |
| 命令行调用 | `python\python.exe download_models.py --lang zh --mirror` |

镜像源为 `https://hf-mirror.com`，也支持 `HF_ENDPOINT` 环境变量。

### 2.3 手动安装依赖与分发瘦身

`安装依赖.bat` / `install_deps.bat` 依次执行：下载 Python 3.12.10 embeddable（缺失时）→ 写入 `python312._pth`（含 `Lib\site-packages`、`import site`）→ 引导 pip（缺失时）→ 从 PyTorch 官方 CPU 源安装 `torch==2.16.0+cpu` / `torchvision==0.29.2+cpu` → 从 PyPI 安装 `transformers==5.27.1`、`timm==1.0.32`、`Pillow==13.0.0`、`pillow-heif==1.9.0`、`numpy==2.5.5`、`huggingface_hub==2.8.0`、`safetensors==0.8.0` → import 自检。

分发时可删除 `python\Lib\site-packages`（约 2 GB），保留 `python\python.exe` 与 `python312._pth`；也可连 `python\` 整个删除，首次运行任一 bat 会自动补齐。

---

## 3. 命令行参考

入口使用包内 `python\python.exe`；根目录同名 `.py` 是薄兼容入口（便携 Python 的隔离模式不会自动加入脚本目录，入口会显式把项目根加入 `sys.path`）。

| 脚本 | 主要参数 |
|---|---|
| `tagger.py`（`tagger_filter.py`） | `--input`（默认 `data\raw`，递归）、`--out`（默认 `data\tagged\auto_<时间戳>.csv`）、`--review`（默认 `review_<out名>`）、`--model`、`--thresholds`、`--device cpu\|cuda`、`--min-score 0.05`、`--inspect`、`--limit`、`--lang zh\|en` |
| `review_web.py`（`review_gui.py`） | `--port 8765`、`--data-dir`（默认 `data`）、`--no-browser`、`--lang zh\|en` |
| `db.py`（`tagger_db.py`） | `--db`、`--data-dir`、`--no-migrate`、`--export-index`、`--lang` |
| `rollback.py`（`rollback_to_raw.py`） | `--apply`（不加为 dry-run）、`--scope review\|broken\|all`、`--db`、`--data-dir`、`--lang` |
| `backfill.py`（`backfill_from_archive.py`） | `--data-dir`、`--csv`、`--lang` |
| `downloads.py`（`download_models.py`） | `--mirror`、`--force`、`--lang` |

`--device cuda` 在 AMD ROCm 上同样走 GPU；也可在 `gpu_python.txt` 中指定另一个带 GPU 版 torch 的 Python 路径（模板见 `gpu_python.txt.example`）。

---

## 4. 打标与阈值

`tagger.py` 递归扫描输入目录，按 `tagger_thresholds.json` 过滤并写出主 CSV 与 `review_` 复核清单；临时 `.part` 文件保证失败不留下半成品。模型/GPU/系统异常会整批非零退出并清理临时 CSV；bat 检查 `errorlevel`，不会误报成功。图片解码失败仍记为 `reject` 并继续处理其余图片。

均衡档阈值（`tagger_thresholds.json`，PixAI 官方默认偏召回如 character 0.27，此处调高以适合数据筛选）：

| 项 | 值 | 作用 |
|---|---:|---|
| `general` | 0.35 | 通用标签过线数 ≥ `min_general_tags`（5） |
| `character` | 0.75 | 具名角色高置信线 |
| `character_recall` | 0.27 | 候选角色召回线；前二名差 < `runner_up_margin`（0.10）判 `ambiguous_character` |
| `rating` | 0.41 | rating 头至少一类达成共识 |
| `style` / `copyright` / `meta` | 0.30 / 0.50 / 0.20 | 仅记录，不作硬门槛 |
| `min_general_tags` | 5 | 通用标签下限 |
| `runner_up_margin` | 0.10 | 角色次高分差值阈值 |

自动判定 `status`：

- `auto_accept`：通用标签 ≥5、具名角色 ≥0.75、rating 共识 ≥0.41、无角色歧义
- `review`：缺少上述任一项，但并非明显无效图
- `reject`：通用标签 <2 且无高置信角色（多为损坏文件、非二次元或严重裁切）

`reasons` 列给出具体原因：`few_general_tags`、`no_high_conf_character`、`ambiguous_character`、`no_rating_consensus`。`--min-score` 默认 0.05（`meta` 类内部单独降到 0.001 以稳定抽取 AI 信号）。

CSV 共 **30 列**：`file`、`status`、`reasons`、`top_character`、`char_score`、`runner_up_character`、`runner_up_score`、`top_style`、`style_score`、`rating`、`rating_score`、`general_tag_count`、`general_tags`、`style_tags`、`copyright_tags`、`character_candidates`、`ai_generated_score`、`ai_assisted_score`、`official_art_score`、`photo_medium_score`、`ai_signal`、`raw_scores`、`human_status`、`human_note`、`human_rating`、`original_file`、`archive_group`、`archived`、`dataset`、`trained`。标签列以 `|` 分隔，`raw_scores` 为按类别截断的 JSON 分数。

---

## 5. 人工复核台

服务默认 `http://127.0.0.1:8765`，中英字典 `I18N.zh` / `I18N.en` 全部对齐，UI 状态（主题、语言、侧栏、照片墙展开、tidy、导出范围）保存在 `localStorage`。

### 5.1 四个视图与职责边界

| 视图 | 职责 |
|---|---|
| **相册管理** `#view-photo` | 只做筛选、照片墙（默认展开，可点小图标收起）、详情弹窗（**纯查看，不能标记**）、归档状态查看、隐藏工具栏 |
| **打标导出** `#view-tagx` | 完整独立筛选 + 快捷范围、raw 打标 / GPU 重检测、卡片就地判定（通过/待定/剔除）与分级（s/q/e/↺）、批量操作、归档执行与撤销、导出复核 CSV / 三库索引、外部数据导入与批次管理 |
| **历史管理** `#view-hist` | 状态变更历史与撤销入口 |
| **审计日志** `#view-audit` | 最近 300 条关键操作审计 |

两页筛选完全独立（`photoFilters` 11 项 / `tagxFilters` 13 项，共享 `filterRows()`）：相册页不含打标、导出、批量与归档执行；打标页控件统一 `tx` 前缀，且拥有训练状态与批次筛选。侧边栏支持「详细 / 仅图标」模式与拖动调宽（150–380px）；深色（默认）/ 浅色主题可切换。

### 5.2 筛选与标记

可叠加筛选：关键词、自动判定（`status`）、人工状态（`human_status`）、生效分级（含人工修正）、分级合理性、AI 信号、归档状态、训练状态、批次、general 标签数区间、更新日期区间。日期输入为语言无关的 `YYYY-MM-DD` 文本（也接受 `/`）；典型复核队列为「自动：待复核 + 人工：未复核 + 未归档」。

- **就地标记**：「打标导出」页预览卡片直接点判定三键与分级按钮，无需打开详情弹窗；按图片 `id` 定位，标记后顺序稳定不跳位（`tagxList()` 缓存顺序）。
- **详情弹窗**：仅打标页弹窗可标记，快捷键 `A/1` 通过、`S/2` 待定、`D/3` 剔除、`←/→` 切图、`Esc` 关闭，标记后自动跳下一张；相册页弹窗为纯查看。弹窗占屏约 88%，右侧操作按钮位置固定。
- **批量与撤销**：全部通过 / 全部剔除 / 清除人工标记 / 应用分级 / 撤销上次批量（最多 20 步），执行前弹二次确认并显示影响条数。人工状态变更写入 `state_history` 并使用 UUID 批次号；撤销只允许 `source='ui'` 且字段为 `human_status/human_rating/human_note` 的批次，若图片之后有新修改则拒绝覆盖。

### 5.3 卡片信息与判定规则

每张卡片显示缩略图、自动与人工判定徽标（白框区分）、文件名、角色与分数、生效分级与 s/q/e 原始分数、分级合理性、AI 生成/辅助/照片分数与徽标、IP、通用标签与未过线原因。缩略图由服务端生成 420px JPEG 并缓存在 `data\thumbs\`。

PixAI 的 rating 三档是独立概率，不要求和为 1，因此 e 与 q 同时偏高属正常。分级合理性按「最高分 − 第二名」与 Danbooru 语义标签核对：

| 判定 | 规则 |
|---|---|
| 合理 | 最高分 ≥0.41、领先第二名 ≥0.30、与标签一致 |
| 接近边界 | 差值 0.10–0.30，建议扫一眼 |
| 边界存疑 | 差值 <0.10，必须看原图定档 |
| 与标签冲突 | 模型判 q/s，但标签含确定性器官/性行为词（如 `pussy`、`penis`、`cum`、`completely_nude`） |
| 缺少 e 标签 | 模型判 e，但无 e 强标签，可能误升档 |
| 低置信 | 最高分 <0.41 |
| 无分数 | 损坏文件等 |

q/e 分界本质是**是否直接可见性器官或露骨性行为**，而非「有没有露点」；`nipples` + `micro_bikini` 通常仍属 q。标签也可能假阳性，最终以看图为准。

**AI 生成信号**（Danbooru meta 头弱参考，非鉴伪结论）：`ai-generated ≥0.80` → `high_ai`；`≥0.50` → `likely_ai`；`ai-assisted ≥0.50` 或 `≥0.25 且 ai-generated ≥0.20` → `ai_assisted`；其余 `none`。只用于来源分层与粗筛，不参与自动剔除或归档判定；不能依赖 JPG 转存后通常已丢失的 `parameters` 元数据。旧 CSV 无独立列时会自动从 `raw_scores.meta` 兜底读取。

---

## 6. 导出

「导出范围」下拉框（`expscope`）对**复核 CSV 与三库索引同时生效**：

- **导出当前筛选**（默认）：按页面实际显示的图片 id 导出，所见即所得；预览、弹窗、批量与导出共用 `tagxList()` 的稳定顺序。
- **导出全部记录**：忽略筛选，导出库内全部记录；此时筛选提示为「全部记录（筛选不生效）」，快捷范围禁用。

### 6.1 导出复核 CSV

写回 `data\tagged\reviewed_<时间戳>.csv`，保留全部 30 列及 `human_status`、`human_note`、`human_rating`、`original_file`、`archive_group`。存在人工修正分级时，导出的 `rating` 保留自动原判、`human_rating` 存人工值，重新导入后「恢复自动」仍可用。每次导出写入 `export_history` 与 `audit_log`，也可在「导出历史」弹窗查看或删除记录（只删记录不删文件）。

### 6.2 导出三库索引

按**同一导出范围**输出 `data\index\index_character.csv`（`name,count,avg_score`）、`index_style.csv`（`name,count`）、`index_pose.csv`（`name,count`），分别是角色主标签、风格+版权标签、姿势/构图锚点标签的**频次统计**，每库最多 200 个标签。确认弹窗与完成提示会明确写出范围、基于多少张图片、以及「输出是标签种类与出现次数，不是图片明细」。

> 三库索引是标签聚合表，不是逐图训练 manifest：不含图片路径、代表样本或质量过滤，不能等同于完整训练数据集。

### 6.3 外部数据导入与训练版本管理

- **导入外部数据**：填图片文件夹路径（可选打标 CSV），图片复制到 `data\library\<批次名>\`（原文件不动），按批次名入库。CSV 支持本工具 30 列格式或 Danbooru 风格 `file, tags[, rating]`。路径匹配优先绝对路径 / 相对源目录完整路径，裸文件名仅在唯一时兜底，同名歧义中止并回滚；复制模式按 SHA-256 复用同内容文件，避免重复副本；失败时清理本轮新增文件。CSV 未覆盖到的图片也会入库供之后打标。
- **批次管理**：显示来源、图片数、已训练数与训练状态；可「标记已训练 / 撤销标记 / 删除记录」。删除只移除批次记录，磁盘图片与 CSV 保留；`own` 批次可标记已训练但不能删除，也不能作为导入批次名。
- **合并导出**：勾选批次（own 默认勾选）→「合并导出勾选批次」，合并成一份含 `dataset`、`trained` 列的 CSV。训练后把对应批次标记「已训练」，再用「训练状态：未训练」筛选导出即可避免重复训练。

---

## 7. 归档与回退

复核台把「打标 → 复核 → 归档」串成闭环，归档工具条位于「打标导出」页「更多工具」中：

```text
data\archived\<时间>\<角色>\<分组>[\<AI 归属>]\<文件名>
```

- **范围**：默认「全部记录」，可切「当前筛选」（跟随打标页筛选 `tagxShown`）；已归档行自动跳过，预览显示「另有 N 张已归档跳过」，后端拒绝源文件位于归档目录的移动请求（幂等）。
- **分组**：`分组=人工判定`（通过/待定/剔除，默认）、`分组=分级 s/q/e`（s_safe/q_questionable/e_explicit，遵循人工修正分级）、`分组=自动判定`（自动通过/自动待复核/自动剔除）；默认只归档已人工复核的图，勾选「含未复核」后可按分级把 raw 全部归位。
- **层级**：默认 `时间 → 角色 → 分组`，四个下拉可从 时间 / 角色 / 人工判定 / 分级 s-q-e / 自动判定 / AI 生成 中任选组合与顺序（重复项自动忽略，文件名始终在最后）；勾选「区分 AI 生成」追加第四层 `AI生成_高置信` / `AI生成_疑似` / `AI辅助` / `非AI_无信号`。自定义层级后 `backfill_from_archive.py` 的旧布局假定不再适用，请改用 CSV 导入回填人工判定。
- **执行与撤销**：先「预览归档」查看目标目录分布，再「执行归档」；同名文件自动加 `_1` 避让。逐条执行文件移动、日志与 SQLite 提交，数据库失败时补偿文件与日志；每次移动写入 `data\archived\_archive_log.jsonl`，「撤销上次归档」按批次原路移回，部分撤销只更新实际恢复成功的记录。若某张图确实缺失，卡片显示「图片缺失」而非空白缩略图。

**对归档图整批重打**：`tagger.py --input` 接受任意目录，无需把图片搬回 `raw` 即可对归档目录重打生成 CSV：

```bash
"<GPU Python 路径>\python.exe" tagger_filter.py --input "data\archived" --out "data\tagged\all_archived.csv" --device cuda
python\python.exe backfill_from_archive.py --csv "data\tagged\all_archived.csv"
```

`backfill_from_archive.py` 按 `<时间>\<角色>\<分组>[/<AI归属>]\<文件名>` 回填 `human_status`，通过 `_archive_log.jsonl` 从旧 CSV 继承 `human_rating` 与 `human_note` 并追加 `archive_group` 列；脚本幂等，首次运行会把原 CSV 备份到 `data\review\<原名>_pre_backfill.csv`。

**回退待复核到 raw**：`回退待复核到raw.bat` 调用 `rollback.py --apply --scope review`，或命令行：

```bash
python\python.exe rollback_to_raw.py --scope review --lang zh        # 预览，不动文件
python\python.exe rollback_to_raw.py --apply --scope review --lang zh # 执行
```

默认 `review` 口径选出 `status=review`、路径失效或 `human_status` 为空的归档图，**移动**（不删除）到 `data\raw`，并同步更新 SQLite（`archived=0`、`human_status=''`、记录 `state_history`）、`_archive_log.jsonl` 与 `data\tagged\all_archived.csv`。`--scope broken` 只挑路径失效/未人工复核，`--scope all` 退回全部归档图。随后筛「未归档 / 人工：未复核」逐张人工判定即可，无需重新自动打标。

---

## 8. 数据库与可靠性

`data\tagger.db`（schema version 3）包含 8 张表：`meta`、`images`、`image_tags`（`image_id` + 类别 + 标签 + 分数）、`datasets`、`state_history`、`archive_moves`、`audit_log`、`export_history`。空库首次启动自动迁移：导入 `data\tagged\*.csv` 与 `_archive_log.jsonl`，按日志归一旧 raw 路径并按归档目录回填 `human_status`。

三层状态：自动层（`status`、`rating`、AI 信号、标签）重打标时刷新；人工层（`human_status`、`human_rating`、`human_note`）优先级最高，重打标不覆盖；生命周期层（`file`、`original_file`、`archived`、`archive_group`）。

已加固的边界：

- 人工撤销只允许 `source='ui'` 的人工字段，归档/训练历史不能串用；批次号用 UUID 防止同毫秒碰撞。
- 导入按异常整体回滚；已有非空 `original_file` 不会被重打标的空值覆盖。
- 解码失败记为 `reject` 继续；模型/GPU/系统异常整批非零退出并清理临时 CSV。
- 外部导入按完整路径优先匹配、同名歧义中止、SHA-256 去重。
- 归档逐条事务、预检未登记文件、失败补偿；撤销归档只处理实际恢复成功的记录。

---

## 9. 测试与开发

```bash
"F:\comfyui-tagger\python\python.exe" -m unittest discover -s tests -v
```

共 **24 项**回归测试，全部使用临时 SQLite 数据库与临时图片，不触碰真实图库：

| 测试文件 | 数量 | 覆盖 |
|---|---:|---|
| `test_db_regressions.py` | 7 | 新/旧 CSV 导入、异常整体回滚、人工撤销边界、归档事务与部分撤销 |
| `test_archive_api.py` | 4 | 归档 API 有效性校验、DB 失败补偿、撤销历史隔离、部分撤销一致性 |
| `test_tagger_errors.py` | 3 | 坏图继续、模型异常非零退出、临时 CSV 清理 |
| `test_import_dataset.py` | 4 | 同名歧义回滚、内容哈希去重、路径归属、重打标保护 `original_file` |
| `test_export_index_scope.py` | 3 | 三库索引按行范围统计、导出文件作用域、API `scope`/`ids` 与空结果 |
| `test_gpu_setup.py` | 3 | 显卡/驱动依赖状态汇总、缺失解释器探测、CPU/GPU 模式持久化与校验 |

前端仍在 `review_web.py` 内嵌（约 2500 行），暂无自动化 DOM 测试；业务逻辑以 Python 单测为主。

---

## 10. GPU 加速、驱动依赖检测与模式选择

便携 Python 自带 CPU 版 torch（约 10 秒/张，跨 AMD / NVIDIA 通用）。GPU 依赖与本环境**完全隔离**：安装到独立的 `python_gpu\` 目录，CPU 模式随时可用，用户可在复核台顶部自由切换「自动模式 / CPU 模式 / GPU 模式」（选择写入 `data\gpu_mode.txt`）。

### 10.1 安装依赖时自动检测显卡与驱动

`安装依赖.bat` / `install_deps.bat` 装完 CPU 依赖后会自动调用 `gpu_setup.py --check`，检测当前电脑实际插的显卡及对应驱动依赖：

| 厂商 | 显卡识别 | 驱动依赖检测 | GPU 版 torch |
|---|---|---|---|
| AMD | `Win32_VideoController` 名称含 AMD / Radeon | `System32\amdhip64_7.dll` / `amdhip64_6.dll` / `amdhip64.dll`、`HIP_PATH` / `ROCM_PATH`、`C:\Program Files\AMD\ROCm`、`python_gpu\...\_rocm_sdk_core\bin` | AMD 官方 `repo.radeon.com/rocm/windows/rocm-rel-7.2.1/` 的 `rocm_sdk_core` / `devel` / `libraries_custom` + `torch 2.9.1+rocm7.2.1`（cp312，HIP SDK 7.2.1 需 Adrenalin 26.2.2+） |
| NVIDIA | 名称含 NVIDIA | `nvidia-smi`、`System32\nvcuda.dll` / `nvml.dll` 与驱动版本 | PyTorch 官方 `download.pytorch.org/whl/cu128` 的 `torch 2.9.1+cu128` + `torchvision 0.24.1+cu128`（CUDA 12.8 运行时随 pip 包安装，需匹配的 NVIDIA 驱动） |

### 10.2 缺失时自动下载

双击 `安装GPU依赖.bat`（中文）或 `install_gpu_deps.bat`（英文），程序会：

1. 检测显卡与驱动依赖；若 AMD 缺少 HIP 运行时，自动从 AMD 官方直链下载约 1.75 GB 的 HIP SDK 安装包（`AMD-Software-PRO-Edition-26.Q3-Win11-For-HIP.exe`，内含 PRO 26.Q3 驱动）到 `downloads\` 并打印管理员静默安装命令（`Start-Process ... -ArgumentList '-install','-install-log',... -NoNewWindow -Wait`）；若 NVIDIA 缺少驱动，输出官方驱动下载页。
2. 复制便携 Python 运行时到 `python_gpu\`（不含 CPU torch），引导 pip 后从官方源下载对应 GPU 版 torch、ROCm SDK 与其余依赖。
3. 实测 `torch.cuda.is_available()`，通过后即可在复核台顶部选「GPU 模式」。

命令行：`python\python.exe gpu_setup.py --check [--status-json] [--lang en]`；`python\python.exe gpu_setup.py --install [--install-driver] [--vendor amd|nvidia]`。加 `--install-driver` 会同时下载驱动安装包（AMD 安装仍需管理员权限）。

### 10.3 模式选择与已有 GPU 环境复用

复核台顶部「自动 / CPU / GPU」下拉控制本次打标是否使用 GPU；「打标导出」页另有「GPU 加速」复选框与「重检测 GPU」按钮。即使未安装 `python_gpu\`，复核台也会按以下优先级探测现成 GPU Python：

1. `python_gpu\python.exe`（本工具安装）
2. 根目录 `gpu_python.txt`（手填路径，最高覆盖优先级）
3. 环境变量 `TAGGER_GPU_PYTHON`
4. 扫描各盘符根目录及常见一级目录（`ai`、`Apps`、`Software`、`Tools`）下的 `StabilityMatrix\Data\Packages\ComfyUI\venv\Scripts\python.exe`、`ComfyUI\venv\Scripts\python.exe`、`ComfyUI_windows_portable\python_embeded\python.exe`

对每个候选实测 `torch.cuda.is_available()`，再以 `torch.version.hip` 区分后端：有 HIP → AMD ROCm，无 HIP → NVIDIA CUDA，两者统一走 `--device cuda`。`gpu_python.txt` 含个人机器绝对路径，**不进 git**。

---

## 11. 常见问题与已知限制

| 问题 | 说明 / 处理 |
|---|---|
| 双击 bat 后闪退或报 `ModuleNotFoundError` | 先运行 `安装依赖.bat`；检查网络/代理 |
| 下载慢或打不开 Hugging Face | 先挂系统代理；模型下载用 `下载模型权重.bat --mirror` 或设置 `HF_ENDPOINT` |
| 新 AMD 电脑只能跑 CPU | 多半缺 HIP 运行时（`amdhip64_*.dll`）：运行 `安装GPU依赖.bat` 下载 AMD HIP SDK 安装包，以管理员权限静默安装（需 Adrenalin 26.2.2+ 驱动），再重跑该脚本；装好后复核台顶部选「GPU 模式」 |
| 新 NVIDIA 电脑只能跑 CPU | 确认 `nvidia-smi` 可用且驱动满足 CUDA 12.8；再运行 `安装GPU依赖.bat` 下载 CUDA 版 torch 到 `python_gpu\` |
| 端口 8765 被占用 / 页面命中旧代码 | 8765 启用 `allow_reuse_address`，重启后务必用 `netstat -ano \| findstr 8765` 确认**只有一个** LISTENING 实例；否则请求会随机命中旧 HTML |
| 卡片显示「无分数」 | 图片损坏（如扩展名与真实格式不符）或解码失败，需剔除 |
| 角色大量 `unknown` / `no_high_conf_character` | 裁切、遮挡、低清导致具名角色置信度不足，用人工复核或后续同角色聚类补齐 |
| 分级 q/e 拿不准 | 用「分级判定=边界冲突」筛出，按 `\|e−q\|` 差值与语义标签核对，最终看图定档 |
| HEIC / AVIF 图片被跳过 | 确认已安装 `pillow-heif`（重跑 `安装依赖.bat`）；支持格式见第 1 节 |
| 是否需要重启 ComfyUI | 不需要。本工具是独立 Python 预处理流程，不注册 ComfyUI 节点、不修改已有 ComfyUI 环境 |
| 导出的 CSV 覆盖了上一份 | 文件名精度只到日期或分钟，`open("w")` 会静默覆盖；重要导出建议及时改名备份 |
| raw 预览不全 | `/api/raw` 只预览前 200 张；打标处理本身不受此限制 |
| 三库索引能否直接训练 | 不能。它是标签频次表；训练前需按目标筛同主题数据、剔除打码/低质图、拼接 caption 并统一尺寸 |
| 本地服务安全边界 | 仅用于本机可信环境：无 Host/Origin 校验与会话令牌，`/img?path=` 可读取任意本机图片路径，写接口不强制 JSON 且无请求体大小上限 |
| 其他未处理项 | 打标/归档并发与程序级单实例、归档崩溃启动对账、`rollback_to_raw` 文件/DB 补偿、删除批次残留 `archive_moves`、人工状态值校验、`sync_tags()` 仅随 general/raw_scores 变化触发、无离线阈值重分类 |

---

## 12. 与下游流程的衔接

典型链路：`data\raw` → 自动打标并入库 → 复核台「打标导出」页筛「自动：待复核 + 人工：未复核 + 未归档」逐张或批量判定 → 执行归档 → 按「导出当前筛选」导出复核 CSV 与三库索引 → 供主线提示词路由与数据集构建使用。

| 产出 | 下游用途 |
|---|---|
| `top_character` + `character_candidates` | 角色锚点库 `character_id` |
| `general_tags` + `style_tags` + `copyright_tags` | 风格簇与 Danbooru 标签锚点 |
| `rating` / `human_rating` | s / q / e 三档提示词与负面词路由 |
| `human_status=pass` + 归档目录 | 语义复核、自然语言 caption 生成与按风格簇构建训练集 |

`raw_scores` 按类别截断为 top24，不适合据此离线降低阈值重算；若需调整阈值，请修改 `tagger_thresholds.json` 后重跑打标。
