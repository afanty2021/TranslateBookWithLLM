# CLAUDE.md

Instructions for Claude Code when working in this repo.

## Language policy

Everything that lives on GitHub must be written in English: code, identifiers, code comments, docstrings, commit messages, PR titles and descriptions, issue text, documentation files (README, CLAUDE.md, etc.), and user-facing strings in committed files.

Replies to the user in chat may follow the language the user writes in (typically French), but any artifact that ends up committed to the repo must be English-only. If the user asks for a comment, doc, or commit message in another language, push back and write it in English.

## Security rules — API keys and secrets

**Absolutely forbidden** to hardcode an API key, token, password, URL containing a secret, or any other credential in a source file, a test, an ad-hoc script, a comment, a doc example, or a commit message. No exceptions, even temporary, even "just for debugging".

**Always** load credentials from `.env` (already gitignored) through the project's existing mechanism. If a variable is missing from `.env`, do not fabricate it or invent a value — ask the user, or fail cleanly with a clear message.

**For examples** in docs or tests that need to illustrate a key format, use an explicit, inert placeholder: `YOUR_API_KEY_HERE`, `sk-xxxxxxxx`, `<REDACTED>`. Never a real key, even expired or disabled — git history keeps it anyway.

**Before each commit**, if the diff includes a literal that looks like a key (long base64/hex string, prefix `sk-`/`Bearer`/`xoxp-`/`ghp_`/`AKIA`/etc., or a variable named `api_key`/`token`/`secret` with a non-empty value), stop and alert the user before proposing the commit.

**If a key is found in existing code** (old hardcoding, forgotten test file), flag it immediately to the user, recommend revoking it on the provider side, and propose moving it to `.env` plus removing the literal.

## Script organization rules

No ad-hoc test or debug scripts at the repo root. The patterns `check_*.py`, `test_*.py`, `debug_*.py`, `scratch_*.py`, `tmp_*.py` at the root are gitignored — this is intentional.

The real entrypoints at the root are `translate.py`, `translation_api.py`, `launcher.py`. Real tests live under `tests/` (pytest) or `tests/standalone/` (manual scripts). If an ad-hoc script becomes useful long-term, move it into `tests/standalone/` or `scripts/` before committing it.

## Prompt change rules — every addition costs the rest of the prompt

Changes to LLM prompts (`src/prompts/`, and any instruction text injected into translation, refinement, glossary or style prompts) do not behave like ordinary code. A system prompt is a shared attention budget: each new instruction, example or warning dilutes the weight of every other one. A fix that solves one failure case can silently degrade quality elsewhere (formatting, tag preservation, tone, glossary adherence, output completeness), especially on small local models.

Rules:

- **Do not patch a prompt by appending a new instruction for each bug.** First ask whether the problem can be solved in code (pre/post-processing, validation, retry, chunking) instead of in the prompt. Prefer the code fix when it exists.
- **When a prompt change is necessary, keep it minimal.** Rephrase or merge with an existing instruction rather than adding a new one. Remove or shorten something if you add something. Never let the prompt grow without a reason that is worth its cost.
- **Prove there is no regression.** A prompt change is not done because the targeted case now works. The primary tool is the prompt regression harness (`tests/prompt_eval/README.md`): run `python -m tests.prompt_eval diff` first to see which corpus cases the change touches, then `python -m tests.prompt_eval run` with at least one small local model (where dilution effects show up first), and paste the generated `report.md` into the PR. Also run the existing prompt tests (`tests/unit/test_plain_text_prompt_structure.py`, `tests/unit/style/`, `tests/unit/glossary/`, and related) and the real-LLM integration tests (`pytest tests/integration/test_real_llm_translation.py -v -m integration`, uses `.env`).
- **Report the evidence.** In the PR description, state which tests and samples were run before and after, and what changed in the outputs. If the regression check could not be run (no LLM available, etc.), say so explicitly instead of claiming the change is safe.


---

# Project Architecture Documentation (fork)

The sections below are the fork's detailed project documentation (Chinese), kept from the fork's CLAUDE.md. The upstream policy above takes precedence where the two conflict.

# TranslateBook with LLM (TBL) - AI上下文文档

## 变更记录 (Changelog)

**2026-12-22 v4**:
- ✅ 更新项目架构以反映当前代码
- ✅ 扩展 LLM Provider 系统：由 v3 的 8 个扩充到 10 个提供商（新增 LiteLLM、MLX）
- ✅ 更新模块结构图和模块索引
- ✅ 更新环境变量配置以匹配 `.env.example`
- ✅ 更新测试策略（unit/integration/e2e/characterization/standalone/prompt_eval）
- ✅ 更新项目统计：251 个 Python 文件，~65,000 行代码

**2026-04-13 v3**:
- ✅ 更新项目架构以反映大规模重构
- ✅ 新增 LLM Provider 系统
- ✅ 新增适配器系统（adapters/）处理不同文件格式和错误恢复
- ✅ 新增分块系统（chunking/）提供智能 Token 分块
- ✅ 新增 DOCX 文档格式支持
- ✅ 新增 Benchmark 框架用于性能测试
- ✅ 新增提示词优化器（tools/prompt_optimizer/）
- ✅ 新增思考行为检测模块（thinking/）

**2025-12-05 v2**:
- ✅ 完成所有模块的CLAUDE.md文档创建
- ✅ 新增persistence、utils、scripts、deployment、blueprints模块文档
- ✅ 为所有模块添加测试策略章节

**2025-12-05 v1**: 初始化项目AI上下文文档，识别核心模块并生成架构总览。

---

## 项目愿景

TranslateBook with LLM (TBL) 是一个基于大语言模型的书籍翻译工具，旨在让用户能够简单、高效地翻译整个书籍、字幕和大型文本。该工具支持本地部署（通过Ollama、MLX）和云端API，确保隐私性同时控制成本。

## 架构总览

### 核心特性
- 🎯 **易于使用**：直观的Web界面，无需技术技能
- 🔒 **隐私保护**：使用Ollama/MLX本地翻译，不向互联网发送文本
- 💰 **成本效益**：本地模型免费使用，云端API成本可控
- 📖 **格式保留**：EPUB保持结构和样式，SRT保持时间轴
- 🚀 **批量翻译**：支持多文件同时翻译
- 🌍 **多语言支持**：支持任意语言间翻译
- ⏸️ **断点续译**：支持暂停和恢复翻译任务
- 🐳 **容器化部署**：提供Docker部署方案
- 🆕 **智能重试**：HTTP 429 速率限制时自动暂停
- 🆕 **自适应上下文**：根据模型能力动态调整上下文窗口
- 🆕 **多提供商支持**：10个LLM提供商可选
- 🆕 **并行翻译**：支持多worker并行翻译（云提供商）

### 技术栈
- **后端**: Python 3.11–3.14, Flask, Flask-SocketIO, WebSocket, SQLite
- **前端**: 原生JavaScript, HTML/CSS
- **AI支持**: 10个LLM提供商（见下文）
- **文件格式**: EPUB, SRT, DOCX, PDF, TXT, Markdown, PGN, FB2
- **部署**: Docker, docker-compose
- **分块**: tiktoken (OpenAI tokenizer)
- **TTS**: edge-tts, Chatterbox (可选)

## 模块结构图

```mermaid
graph TD
    A["(根) TranslateBookWithLLM"] --> B["src"];
    A --> C["scripts"];
    A --> D["deployment"];
    A --> E["benchmark"];
    A --> F["tools"];
    A --> G["tests"];
    A --> H["docs"];

    B --> I["api"];
    B --> J["core"];
    B --> K["persistence"];
    B --> L["utils"];
    B --> M["web"];
    B --> N["prompts"];
    B --> O["tts"];
    B --> P["common"];

    J --> Q["llm"];
    J --> R["adapters"];
    J --> S["chunking"];
    J --> T["docx"];
    J --> U["epub"];
    J --> V["fb2"];
    J --> W["pdf"];
    J --> X["markdown"];
    J --> Y["glossary"];
    J --> Z["style"];
    J --> AA["refine"];
    J --> AB["job"];
    J --> AC["progress"];
    J --> AD["pricing"];
    J --> AE["term_fix"];
    J --> AF["common"];

    Q --> AG["providers"];
    Q --> AH["thinking"];
    Q --> AI["utils"];

    click C "./scripts/CLAUDE.md" "查看 scripts 模块文档"
    click D "./deployment/CLAUDE.md" "查看 deployment 模块文档"
    click J "./src/core/CLAUDE.md" "查看 core 模块文档"
    click Q "./src/core/llm/" "查看 llm 模块"
    click R "./src/core/adapters/" "查看 adapters 模块"
```

## 模块索引

| 模块路径 | 职责 | 入口文件 | 文档状态 |
|---------|------|----------|----------|
| **src** | 源代码主目录 | - | ✅ 已完成 |
| └─ api | REST API和WebSocket | routes.py | ✅ 已完成 |
| 　  └─ blueprints | API路由蓝图 | config_routes.py | ✅ 已完成 |
| └─ core | 翻译引擎和LLM集成 | translator.py | ✅ 已完成 |
| 　  └─ llm | LLM Provider系统 | factory.py | ✅ 已完成 |
| 　  │  └─ providers | 10个LLM提供商 | - | ✅ 已完成 |
| 　  │  └─ thinking | 思考行为检测 | detection.py | ✅ 已完成 |
| 　  │  └─ utils | LLM工具函数 | context_detection.py | ✅ 已完成 |
| 　  └─ adapters | 文件格式适配器 | format_adapter.py | ✅ 已完成 |
| 　  └─ chunking | 智能分块系统 | token_chunker.py | ✅ 已完成 |
| 　  └─ docx | DOCX文档处理 | - | ✅ 已完成 |
| 　  └─ epub | EPUB文件处理 | translator.py | ✅ 已完成 |
| 　  └─ common | 通用工具 | - | ✅ 已完成 |
| 　  └─ fb2 | FB2文档处理 | - | ✅ 已完成 |
| 　  └─ pdf | PDF文档处理 | - | ✅ 已完成 |
| 　  └─ markdown | Markdown文档处理 | - | ✅ 已完成 |
| 　  └─ glossary | 术语表系统 | - | ✅ 已完成 |
| 　  └─ style | 风格提取和应用 | - | ✅ 已完成 |
| 　  └─ refine | 翻译精修系统 | - | ✅ 已完成 |
| 　  └─ job | 任务管理 | - | ✅ 已完成 |
| 　  └─ progress | 进度跟踪 | - | ✅ 已完成 |
| 　  └─ pricing | 成本估算 | - | ✅ 已完成 |
| 　  └─ term_fix | 术语修复 | - | ✅ 已完成 |
| └─ persistence | 数据持久化和检查点 | database.py | ✅ 已完成 |
| └─ utils | 工具函数和安全 | file_utils.py | ✅ 已完成 |
| └─ web | Web界面 | templates/translation_interface.html | ✅ 已完成 |
| 　  └─ static/js | 前端JavaScript | index.js | ✅ 已完成 |
| └─ prompts | 提示词系统 | prompts.py | ✅ 已完成 |
| └─ tts | 文本转语音 | - | ✅ 已完成 |
| └─ common | 通用工具 | - | ✅ 已完成 |
| **scripts** | 安装和配置脚本 | setup_config.py | ✅ 已完成 |
| **deployment** | Docker部署配置 | docker-compose.yml | ✅ 已完成 |
| **benchmark** | 性能测试框架 | cli.py | ✅ 已完成 |
| **tools** | 开发工具 | - | ✅ 已完成 |
| 　  └─ prompt_optimizer | 提示词优化器 | optimize.py | ✅ 已完成 |

## LLM Provider 系统

### 支持的提供商

| 提供商 | 标识符 | 模型示例 | 特点 |
|--------|--------|----------|------|
| **Ollama** | `ollama` | qwen3:14b, llama3 | 本地免费，隐私保护 |
| **OpenAI** | `openai` | gpt-4o, gpt-4o-mini | 官方API，质量稳定 |
| **Gemini** | `gemini` | gemini-3.6-flash | Google最新模型 |
| **DeepSeek** | `deepseek` | deepseek-v4-pro | 中文优化，成本低 |
| **Mistral** | `mistral` | mistral-large-latest | 欧洲AI，128K上下文 |
| **OpenRouter** | `openrouter` | anthropic/claude-4.5-haiku | 200+ 模型市场 |
| **Poe** | `poe` | claude-sonnet-5.5 | 多平台聚合 |
| **NVIDIA NIM** | `nim` | meta/llama-3.1-8b-instruct | NVIDIA云端推理 |
| **LiteLLM** | `litellm` | 100+ 提供商 | 统一网关（CLI；Web UI 暂无入口） |
| **MLX** | `mlx` | mlx-community/translategemma-12b-it-4bit | Apple Silicon 本地推理 |

> 注：OpenAI 的 `gpt-4o` / `gpt-4o-mini` 仅为示例，并非默认值——未设置模型时 factory 回退到 `DEFAULT_MODEL`（默认 `qwen3:14b`）；provider/factory 路径不存在 `OPENAI_MODEL` 环境变量（仅 `benchmark/` 使用）。

### 配置示例

```bash
# 在 .env 文件中配置
LLM_PROVIDER=ollama  # 选择提供商
DEFAULT_MODEL=qwen3:14b

# OpenAI 配置
OPENAI_API_KEY=YOUR_API_KEY_HERE
OPENAI_API_ENDPOINT=https://api.openai.com/v1/chat/completions

# DeepSeek 配置
DEEPSEEK_API_KEY=YOUR_API_KEY_HERE
DEEPSEEK_MODEL=deepseek-v4-pro

# OpenRouter 配置
OPENROUTER_API_KEY=YOUR_API_KEY_HERE
OPENROUTER_MODEL=anthropic/claude-4.5-haiku

# MLX 配置（Apple Silicon）
MLX_API_KEY=  # 可选，本地服务器无需认证
MLX_MODEL=mlx-community/translategemma-12b-it-4bit
MLX_API_ENDPOINT=http://localhost:8080/v1/chat/completions
```

## 新增功能详解

### 1. 输出文件名占位符

支持动态生成输出文件名：

```bash
# 占位符选项
OUTPUT_FILENAME_PATTERN={originalName} ({targetLang}) ({model})_{date}.{ext}

# 可用占位符：
# {originalName} - 原始文件名
# {targetLang} - 目标语言
# {sourceLang} - 源语言
# {model} - 模型名称（已清理）
# {date} - YYYY-MM-DD
# {datetime} - YYYY-MM-DD_HH-MM-SS
# {ext} - 文件扩展名
```

### 2. HTTP 429 自动暂停

当遇到速率限制时自动暂停翻译：

```bash
# 自动重试配置
MAX_TRANSLATION_ATTEMPTS=3  # 最大重试次数
REQUEST_TIMEOUT=300  # 请求超时
AUTO_PAUSE_ON_RATE_LIMIT=true  # 速率限制时自动暂停
RATE_LIMIT_AUTO_RESUME_DELAY=60  # 自动恢复延迟
```

### 3. 自适应上下文重试

智能上下文调整机制：

```bash
# 上下文管理
OLLAMA_NUM_CTX=4096  # 上下文窗口大小
AUTO_ADJUST_CONTEXT=true  # 自动调整
MAX_TOKENS_PER_CHUNK=450  # 每块最大Token数
SOFT_LIMIT_RATIO=0.8  # 软限制比例
ADAPTIVE_CONTEXT_INITIAL=2048  # 自适应上下文初始值
ADAPTIVE_CONTEXT_STEP=2048  # 自适应上下文步长
```

### 4. 思考行为检测

自动检测和处理模型的思考输出（thinking tokens）：

- 自动提取 `<thinking>` 标签内容
- 缓存思考过程用于调试
- 支持官方 OpenAI Thinking API
- 支持 OpenRouter/DeepSeek/Poe 的 reasoning 控制

### 5. 并行翻译

支持多worker并行翻译（云提供商）：

```bash
# 并行翻译配置
PARALLEL_TRANSLATIONS=1  # 并行worker数量（默认1，串行）
MAX_PARALLEL_TRANSLATIONS=16  # 并行worker上限
```

仅 Ollama（`LOCAL_PROVIDERS = {'ollama'}`）始终强制为 1，因为单实例会序列化请求。MLX 虽为本地推理，但不在 `LOCAL_PROVIDERS` 内，并行数不强制为 1。

### 6. 多密钥轮换

支持多API密钥轮换，用于扩展免费配额：

```bash
# 多密钥配置（逗号分隔）
GEMINI_API_KEY=YOUR_KEY_1,YOUR_KEY_2,YOUR_KEY_3
OPENAI_API_KEY=YOUR_KEY_1,YOUR_KEY_2
```

详细指南：`docs/API_KEY_ROTATION.md`

## 运行与开发

### 开发环境设置
```bash
# 1. 克隆项目
git clone https://github.com/hydropix/TranslateBookWithLLM
cd TranslateBookWithLLM

# 2. 配置环境
cp .env.example .env
# 编辑 .env 配置LLM提供商

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动开发服务器
python translation_api.py
# 或使用 launcher.py
python launcher.py
```

### Docker部署
```bash
# 1. 进入部署目录
cd deployment

# 2. 配置环境
cp .env.docker.example .env
# 编辑 .env 配置LLM提供商

# 3. 启动服务
docker-compose up -d

# 4. 测试部署
./test_docker.sh
```

### 环境变量配置

完整配置见 `.env.example`。主要配置项：

```bash
# === LLM提供商选择 ===
LLM_PROVIDER=ollama  # ollama|poe|gemini|openai|openrouter|mistral|deepseek|nim|mlx（与 .env.example 一致；litellm 在 SUPPORTED_PROVIDERS 中但该注释未列出）

# === Ollama配置 ===
OLLAMA_API_ENDPOINT=http://localhost:11434/api/generate
DEFAULT_MODEL=qwen3:14b

# === OpenAI配置 ===
OPENAI_API_KEY=
OPENAI_API_ENDPOINT=https://api.openai.com/v1/chat/completions

# === Gemini配置 ===
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.6-flash
GEMINI_SAFETY_THRESHOLD=BLOCK_NONE

# === DeepSeek配置 ===
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-v4-pro
DEEPSEEK_DISABLE_THINKING=true

# === Mistral配置 ===
MISTRAL_API_KEY=
MISTRAL_MODEL=mistral-large-latest

# === OpenRouter配置 ===
OPENROUTER_API_KEY=
OPENROUTER_MODEL=anthropic/claude-4.5-haiku
OPENROUTER_DISABLE_THINKING=true

# === Poe配置 ===
POE_API_KEY=
POE_MODEL=claude-sonnet-5.5
POE_DISABLE_THINKING=true
POE_DISABLE_WEB_SEARCH=true

# === NVIDIA NIM配置 ===
NIM_API_KEY=
NIM_MODEL=meta/llama-3.1-8b-instruct

# === MLX配置（Apple Silicon）===
MLX_API_KEY=
MLX_MODEL=mlx-community/translategemma-12b-it-4bit
MLX_API_ENDPOINT=http://localhost:8080/v1/chat/completions
# 注意：mlx 不能用 translate.py --provider mlx 显式选择；通过 .env 的
# LLM_PROVIDER=mlx（不带 --provider）或 Job 配置使用，Web UI 暂无 MLX 入口

# === 服务器配置 ===
PORT=5000
HOST=127.0.0.1
OUTPUT_DIR=translated_files

# === 翻译设置 ===
MAX_TOKENS_PER_CHUNK=450
SOFT_LIMIT_RATIO=0.8
OLLAMA_NUM_CTX=4096
AUTO_ADJUST_CONTEXT=true
MAX_TRANSLATION_ATTEMPTS=3
REQUEST_TIMEOUT=300

# === 并行翻译 ===
PARALLEL_TRANSLATIONS=1
MAX_PARALLEL_TRANSLATIONS=16

# === 输出文件名 ===
OUTPUT_FILENAME_PATTERN={originalName} ({targetLang}).{ext}

# === 速率限制处理 ===
AUTO_PAUSE_ON_RATE_LIMIT=true
RATE_LIMIT_AUTO_RESUME_DELAY=60

# === 多密钥轮换 ===
# 所有 *_API_KEY 变量支持逗号分隔的多密钥
# 详细指南：docs/API_KEY_ROTATION.md

# === TTS配置（可选）===
TTS_ENABLED=false
TTS_PROVIDER=edge-tts
TTS_VOICE=

# === Webhook通知（可选）===
NOTIFY_WEBHOOK_URL=
NOTIFY_ON_SUCCESS=true
NOTIFY_ON_FAILURE=true
```

> 注意：上表镜像 `.env.example`，但两处值与 `src/config.py` 的代码默认值不一致——`OPENROUTER_MODEL` 代码默认 `anthropic/claude-sonnet-5.5`（`.env.example` 为 `anthropic/claude-4.5-haiku`），`MAX_TRANSLATION_ATTEMPTS` 代码默认 `'2'`（`.env.example` 为 `3`）。未提供 `.env` 时以代码默认行为为准。

## 测试策略

### 测试架构
```
tests/
├── unit/              # 单元测试（含子目录：epub/ glossary/ job/ style/ term_fix/ prompt_eval/）
├── integration/       # 集成测试（默认排除，需 -m integration）
│   ├── test_real_llm_translation.py  # 真实 LLM 集成测试
│   ├── test_style_preset_end_to_end.py
│   ├── test_boundary_fallback_integration.py
│   └── test_epub_fallback_simple_format.md
├── e2e/              # 端到端测试（真实服务器 + LLM + Chromium/Playwright）
├── characterization/ # 特征测试（定义当前行为，golden 基准 + fake_llm 驱动）
├── standalone/        # 独立手动测试脚本（manual_*.py / repro_*.py，手动执行）
├── test_adapters/     # 格式适配器测试（PGN/SRT）
├── test_docx/         # DOCX 处理测试
├── test_pdf/          # PDF 处理测试
├── test_common/       # 通用工具测试（当前仅含 __init__.py，暂无测试用例）
├── fixtures/          # 测试数据
│   ├── books/         # 测试书籍数据
│   ├── cjk_epub/      # CJK EPUB 测试
│   ├── fb2/           # FB2 测试
│   └── markdown/      # Markdown 测试
└── prompt_eval/       # 提示词评估系统（arms.py/judge.py/runner.py + corpus/ 语料）
```

pytest 通过 `pytest.ini` 的 `addopts` 默认排除 integration 和 e2e 标记（`-m "not integration and not e2e"`）。

### 测试命令
```bash
# 运行所有测试（默认排除 integration 和 e2e）
python -m pytest tests/

# 单元测试
python -m pytest tests/unit/

# 集成测试（需要 .env 中的真实 LLM 配置；必须带 -m integration，否则会被 pytest.ini 的 addopts 排除）
python -m pytest tests/integration/ -m integration

# 端到端测试（需要真实服务器、LLM key 和浏览器）
python -m pytest tests/e2e/ -m e2e
```

### Benchmark 测试
```bash
# 运行性能基准测试（Ollama 本地模型）
python -m benchmark.cli run -m qwen3:14b -l fr de

# 运行性能基准测试（OpenRouter 云模型）
python -m benchmark.cli run --provider openrouter --openrouter-key YOUR_KEY

# 查看基准测试结果
python -m benchmark.cli list

# 生成基准测试 wiki 页面
python -m benchmark.cli wiki
```

## 编码规范

### 工具链
- **ruff**（lint）：保守规则集，只检查语法错误、未定义名称、未使用的导入/变量，不做风格/格式化检查
- **isort**：`--profile black` 风格导入排序
- **pre-commit**：语法检查（check-ast）、YAML 语法检查、行尾/尾随空格清理
- **pytest**：`tests/unit` 单元测试（pre-commit 阶段运行）

### Python代码风格
- 使用4个空格缩进
- 遵循PEP 8规范
- 使用类型提示（Type Hints）
- 函数和类需要文档字符串

### 命名约定
- 文件名：小写字母，下划线分隔
- 类名：PascalCase（大驼峰）
- 函数和变量：snake_case（小写下划线）
- 常量：大写字母，下划线分隔
- 私有成员：前缀下划线

### Git提交规范
```
type(scope): description

feat: 新功能
fix: 修复bug
docs: 文档更新
style: 代码格式
refactor: 重构
test: 测试
chore: 构建或工具
```

## AI使用指引

### 代码生成准则
1. **优先理解现有架构**：使用提供的CLAUDE.md文档了解模块结构
2. **遵循设计模式**：保持与现有代码的一致性
3. **添加类型提示**：确保代码的类型安全
4. **编写测试**：每个新功能都需要相应的测试
5. **更新文档**：修改代码后同步更新CLAUDE.md

### 添加新的 LLM Provider

```python
# 1. 在 src/core/llm/providers/ 目录创建新文件
# 例如: myprovider.py

from typing import Optional, Union, List

from src.core.llm.base import LLMProvider, LLMRequest, LLMResponse

class MyProvider(LLMProvider):
    """Provider 实现：只需实现 _send，基类拥有共享请求循环
    （重试/限流/上下文溢出处理；通用上下文窗口自适应不在基类职责内）。"""

    DISPLAY_NAME = "MyProvider"

    def __init__(self, api_key: Union[str, List[str]], model: str = "",
                 *, retry_policy=None, temperature: Optional[float] = None,
                 log_callback=None):
        # 接收 factory 传入的 kwargs，并转交给基类（参考 providers/gemini.py）
        super().__init__(model, api_keys=api_key, provider_name="myprovider",
                         retry_policy=retry_policy, temperature=temperature,
                         log_callback=log_callback)

    async def _send(self, request: LLMRequest) -> LLMResponse:
        # 执行一次请求并返回解析后的响应
        # 失败时抛出 ProviderError（或让 httpx 错误直接抛出）
        pass

# 2. 在 src/core/llm/factory.py 中导入新 provider 并在 create_llm_provider
#    中添加分支（部分 provider 在分支内懒导入，如 mlx）
# 3. 在 src/core/llm/provider_config.py 的 SUPPORTED_PROVIDERS 中添加 provider 类型
# 4. 需要 API 密钥的 provider：在 src/core/llm/credentials.py 的
#    PROVIDER_KEY_SETTINGS 中登记 provider -> 密钥变量；仅当无条件需要
#    密钥时再加入 KEY_REQUIRED_PROVIDERS（openai/mlx 在前者中但不在后者中）
# 5. 如需公开导入，在 src/core/llm/__init__.py 导出并加入 __all__
#    （并非所有 provider 都导出，如 nim/mlx）
# 6. 在 .env.example 中添加配置说明
# 7. 更新文档
```

### 添加新的文件格式支持

```python
# 1. 在 src/core/adapters/ 创建新适配器
# 例如: myformat_adapter.py

from typing import Any, Dict, List

from src.core.adapters.format_adapter import FormatAdapter
from src.core.adapters.translation_unit import TranslationUnit

class MyFormatAdapter(FormatAdapter):
    """FormatAdapter 抽象接口：准备文件、拆分/保存翻译单元、重建输出、断点续译。
    方法签名须与 format_adapter.py 完全一致，否则恢复/保存语义会出错。"""

    def __init__(self, input_file_path: str, output_file_path: str,
                 config: Dict[str, Any]):
        super().__init__(input_file_path, output_file_path, config)

    async def prepare_for_translation(self) -> bool:
        # 准备工作（读取、解析等）
        pass

    def get_translation_units(self) -> List[TranslationUnit]:
        # 返回有序翻译单元列表
        pass

    async def save_unit_translation(self, unit_id: str,
                                    translated_content: str) -> bool:
        # 保存单个翻译单元；成功返回 True，失败返回 False
        pass

    async def reconstruct_output(self, bilingual: bool = False) -> bytes:
        # 重建最终输出文件
        pass

    async def resume_from_checkpoint(self, checkpoint_data: Dict[str, Any]) -> int:
        # 从检查点恢复；返回第一个待翻译单元的索引（续译位置）
        pass

    async def cleanup(self):
        # 清理临时资源
        pass

    @property
    def format_name(self) -> str:
        # 返回格式标识（如 "myformat"）；必须是 @property
        pass

# 2. 仅当格式走通用适配器路径时，在 src/core/adapters/translate_file.py
#    的 adapter_map 中注册（当前仅 txt/srt/pgn/md 走此路径；
#    epub/docx/fb2/pdf 各有专用翻译器，不经过 adapter_map）
# 3. 在 FILE_TYPE_BY_EXTENSION 中添加扩展名映射
# 4. 在 .env.example / 文档中添加说明
```

### 调试技巧
- 使用 `DEBUG_MODE=true` 启用详细日志
- 检查 `translation_api.py` 中的调试模式设置
- 查看 WebSocket 消息了解实时状态
- 使用 SQLite 数据库查看翻译进度
- 查看 `benchmark/` 目录了解性能指标

## 项目统计

- **总文件数**: 251个 Python 文件（src目录）
- **代码行数**: ~65,000 行
- **支持格式**: 8种（EPUB, SRT, DOCX, PDF, TXT, Markdown, PGN, FB2）
- **LLM提供商**: 10个
- **测试覆盖率**: 待更新

## 参考资源

### 官方文档
- [项目 README](README.md)
- [Docker 部署指南](docs/DOCKER.md)
- [Benchmark 文档](docs/BENCHMARK.md)
- [提示词优化器文档](tools/prompt_optimizer/README.md)

### API 文档
- [OpenAI API](https://platform.openai.com/docs)
- [Google Gemini API](https://ai.google.dev/docs)
- [DeepSeek API](https://platform.deepseek.com/docs)
- [Mistral API](https://docs.mistral.ai/)
- [OpenRouter API](https://openrouter.ai/docs)
- [Poe API](https://poe.com/api_key)
- [NVIDIA NIM](https://build.nvidia.com/)

---

**文档维护**: 本文档由AI生成和维护；`scripts/` 中没有自动更新本文件的初始化脚本，每次代码变更后请按架构、配置与测试策略同步更新。
**最后更新**: 2026-12-22
**版本**: 4.0
