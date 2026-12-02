# 本地开发环境：venv 路径失效与依赖缺失

> 范围：**开发者本机**的 Python 虚拟环境，不是线上故障。
> 触发场景：仓库目录改名（`movo` → `mogo`）、把 `.venv` 从别处复制过来、
> 或按旧版依赖清单重建 venv。

## 1. 症状

### 1.1 `bin/` 下脚本报 `bad interpreter`

```bash
$ services/chat-api/.venv/bin/uvicorn --version
bad interpreter: /Users/cooper/Github/movo/services/chat-api/.venv/bin/python:
no such file or directory

$ services/document-parser/.venv/bin/pip --version
bad interpreter: /Users/cooper/Github/movo/services/document-parser/.venv/bin/python3:
no such file or directory
```

**但 `python -m pip` / `python -m pytest` 仍然正常**——这是最容易误判的地方：

```bash
# 能跑（python 本体是符号链接，能自解析）
services/chat-api/.venv/bin/python -m pytest -q
```

于是很容易以为「pip 坏了」去重装，实际只是脚本里的**绝对路径**失效。

### 1.2 `activate` 后路径仍是旧目录

```bash
$ source services/chat-api/.venv/bin/activate
$ echo $VIRTUAL_ENV
/Users/cooper/Github/movo/services/chat-api/.venv    # ← 旧路径
```

### 1.3 依赖缺失导致测试成片失败

```bash
ModuleNotFoundError: No module named 'numpy'
ImportError: ... onnxruntime ...
```

`document-parser` 的 OCR 用例（`test_office_embedded_image_ocr.py` /
`test_pdf_text_recovery.py`）需要 `numpy` / `rapidocr` / `onnxruntime` /
`opencv-python`，本地 venv 常缺这几项。

## 2. 根因

**venv 是不可重定位的**。创建时把绝对路径写进了三处：

| 位置 | 内容 |
|---|---|
| `bin/<tool>` 首行 | `#!/abs/path/.venv/bin/python` |
| `bin/activate*` | `VIRTUAL_ENV='/abs/path/.venv'` |
| `pyvenv.cfg` 相关引用 | 解释器 home 等 |

目录一改名，这三处全部指向不存在的路径。2026-12-02 实测：仓库改名后
`services/chat-api/.venv` 有 **53 个**脚本失效、`services/document-parser/.venv`
有 **23 个**（含 `activate` / `celery` / `coverage` / `cffi-gen-src` 等）。

## 3. 恢复

### 3.1 一条命令修好

```bash
# 预览（不写文件）
scripts/fix_venv_shebang.sh --dry-run

# 修复所有 services/*/.venv 与 ./.venv
scripts/fix_venv_shebang.sh

# 只修一个
scripts/fix_venv_shebang.sh services/chat-api/.venv

# 已知旧路径时最可靠（改名场景）
scripts/fix_venv_shebang.sh --old /Users/cooper/Github/movo/services/chat-api/.venv

# CI / 自检：有失效路径则 exit 1
scripts/fix_venv_shebang.sh --check
```

脚本只改**确认失效**的路径：shebang 指向的解释器不存在（或不是绝对路径）、
或文本里的 venv 根不存在。仍然有效的路径一律不动，因此可重复执行（幂等）。

### 3.2 临时绕过（不修 venv 也能干活）

```bash
services/chat-api/.venv/bin/python -m pip install <pkg>
services/chat-api/.venv/bin/python -m pytest -q
```

`python -m <module>` 走的是解释器自身，不经过 `bin/` 下那些坏掉的包装脚本。

### 3.3 补齐 document-parser 的 OCR 依赖

按 `services/document-parser/requirements-docling.txt` 的**固定版本**装，
不要装最新版：

```bash
cd services/document-parser
./.venv/bin/python -m pip install "numpy>=1.24.0,<3.0.0"
./.venv/bin/python -m pip install "rapidocr==3.8.4"
./.venv/bin/python -m pip install "onnxruntime==1.22.1"
./.venv/bin/python -m pip install "opencv-python==4.10.0.84"
```

两条容易踩的坑：

1. **`rapidocr==3.8.4` 不能升到 3.9+**：3.9 起默认切 PP-OCRv6，而离线 bundle
   里是 v4，本地与容器行为会不一致。
2. **`opencv-python` 要显式降到 `4.10.0.84`**：`rapidocr` 默认会拉 5.x，
   而容器内实测是 `cv2 4.10.0`。不降级则本地通过、容器可能表现不同。
   该版本有 `cp37-abi3` wheel，Python 3.13 可直接装。

对齐后的目标状态（与容器一致）：

| 包 | 版本 |
|---|---|
| numpy | 2.5.5 |
| opencv-python | 4.10.0.84 |
| onnxruntime | 1.22.1 |
| rapidocr | 3.8.4 |

## 4. 验证

```bash
# venv 内脚本全部可用、且无残留失效路径
scripts/fix_venv_shebang.sh --check

services/chat-api/.venv/bin/uvicorn --version      # 应打印版本，而非 bad interpreter

# document-parser 应全绿（2026-12-02 实测 68 passed / 7 skipped）
cd services/document-parser && ./.venv/bin/python -m pytest tests -q
```

## 5. 不要做的事

- **不要把 `.venv` 提交进仓库**（`.gitignore:323` 已排除）：依赖由
  `requirements*.txt` 声明，venv 只在本机重建。
- **不要为了绕过路径问题去重装 pip / 重装 venv**：先跑 `--check` 确认是不是
  路径问题；确实是路径问题，`fix_venv_shebang.sh` 一条命令就够。
- **不要给 `bin/` 下的脚本手工 `sed -i`**：macOS 的 BSD sed 对 `-i ''` 的处理
  与 GNU 不同，容易把替换表达式当文件名（实测报 `No such file or directory`）。
  用脚本，它内部按 UTF-8 读写并跳过二进制与符号链接。
