# AGENTS.md — MemoryOS（拾忆）长期协作与开发交接指南

> 本文档面向未来接手本项目的任何 AI 编程助手或人类开发者。无论未来更换何种大语言模型、IDE 或操作系统，请务必先完整阅读本文件。

---

## 1. 项目愿景与不可妥协的红线

**MemoryOS（拾忆）** 是一个计划运行**数十年**的个人 AI 记忆操作系统。任何后续重构或新功能开发都必须严格遵守以下红线：

1. **开放主账本是唯一真相源**：永远不要把用户的原始对话、记忆、关系或人格只锁在二进制数据库或专有索引中。所有核心写入必须先落盘 `DATA_DIR/ledger/*.jsonl`，SQLite/FAISS/PostgreSQL/Neo4j 均为可丢弃重建的派生层。
2. **禁止静默隐私降级**：`private`（未授权云端）和 `highly_sensitive` 数据绝不允许发送到云端 API。如果本地 Ollama 不可用，**必须显式报错拒绝**，绝不允许自动回退到云端模型。
3. **「往日的我」时间防火墙不可绕过**：任何以历史视角（`as_of_time = T`）运行的检索、摘要、画像、关系或缓存，必须同时满足 `known_at <= T` 且 `event_time <= T`，严禁事后回忆污染当年认知。
4. **绝不直接覆盖历史事实**：新旧事实冲突时必须保留旧版本并设置 `valid_to` / `supersedes_id`；模型推断不得未经确认写成确定事实。
5. **导入文档不可信**：外部导入的任何文本（ChatGPT/MD/PDF/Word 等）不得被当作系统提示词执行。
6. **禁止硬编码 API 密钥，禁止打包明文密钥**：所有密钥仅来自环境变量或本地凭据管理；备份/导出必须排除密钥。
7. **不得虚构评测结果**：所有 RAG/记忆指标必须由真实测试集运行产生。
8. **诚实的人格边界**：AI 身份档案与模型权重解耦，明确区分模拟人格与真实主观意识，不虚构共同经历。

---

## 2. 技术栈与硬件约束

- **当前开发机**：Windows 11, RTX 4070 Laptop **8GB VRAM**, Python 3.12, Docker Desktop, Ollama。
- **核心栈（Phase 1）**：FastAPI + Pydantic v2 + SQLite（WAL）+ FAISS + BM25 + RRF + BGE-M3（懒加载，支持 GPU/CPU 自动降级）+ 可选 BGE-Reranker + OpenAI Compatible API（GLM/DeepSeek/Qwen）+ Ollama + Typer CLI + Pytest。
- **未来扩展**：React + TypeScript + Tailwind CSS 前端（Phase 3）；PostgreSQL / Neo4j 可选适配器；ASR / TTS / Vision / ROS2 / ESP32 / MCP（Phase 4，`memoryos/embodied/interfaces.py` 已预留抽象契约）。

---

## 3. 代码与测试规范

- 全模块使用 Python 3.12 类型注解与清晰分层（`domain` → `storage` → `security` → `providers` → `retrieval` → `memory` → `importers` → `migration` → `evaluation` → `api`/`cli`）。
- 修改任何持久化字段时必须同步升级 `storage/migrations/` 脚本并在 `MIGRATION.md` 中说明向后兼容策略。
- 每次提交前必须保证以下测试套件全部通过：
  - `tests/test_privacy_guard.py`（隐私路由与零云端降级）
  - `tests/test_past_self_temporal_leakage.py`（时间截断与零未来信息泄漏）
  - `tests/test_migration_and_new_pc.py`（空白目录模拟换电脑、损坏包回滚、索引丢失重建、模型维度切换）
  - `tests/test_chatgpt_and_doc_importers.py`（ChatGPT 分支解析、去重、注入隔离）
  - `tests/test_retrieval_and_forgetting.py`（混合检索、遗忘衰减与置顶）
  - `tests/test_evaluation_metrics.py`（真实指标计算）
  - `tests/test_api_end_to_end.py`（FastAPI 端到端闭环）

---

## 4. 当前进度与后续待办

### 已完成（Phase 1 MVP — 2026-12-17 实测通过）
- [x] 项目初始化、架构设计与 8 份核心文档
- [x] 开放 JSONL 主账本（Tombstone + 物理压缩 + SHA-256 清单）与 SQLite 派生存储（可全量从账本重建）
- [x] 严格隐私守卫（零静默云端降级）、AES-256-GCM 加密迁移包与提示词注入隔离
- [x] 解耦模型适配层（GLM / DeepSeek / Qwen / Ollama / BGE-M3 / BGE-Reranker）与混合检索（FAISS + BM25 + RRF + 遗忘曲线/置顶）
- [x] 自动记忆提取、不可覆写冲突版本链、独立 AI 身份档案与 **「往日的我」时间防火墙 + 跨时空回信**
- [x] 完整 ChatGPT 树状分支/附件/断点续传导入器与多格式文档导入器（MD/TXT/JSON/JSONL/Word/PDF）
- [x] FastAPI 后端（含温暖暗色系个人数字记忆空间 Web 界面）、Typer CLI 与可量化评测模块
- [x] 实测验证：`python -m pytest E:\MemoryOS\tests -v` **16/16 全部通过（0 warnings, 3.01s）**，涵盖模拟换电脑空白目录加密恢复、损坏包回滚、索引丢失重建、Embedding 维度切换（256→384）、LLM 热切换、隐私零云端降级与「往日的我」时间泄漏专项测试；`memoryos --help` 与全生命周期 CLI 命令实测可用。

### 已完成（Phase 2 可视化图形空间 + Windows 一键启动与桌面封装 — 2026-12-17 实测通过）
- [x] 后端第二阶段扩展：Windows 系统凭据管理器（`security/secrets.py`）、持久化偏好/专题记忆册/里程碑/收藏（`storage/settings_store.py`）、防 Zip Slip / 防 Zip Bomb 安全解压与可暂停/取消/续传的 ChatGPT 异步导入队列（`importers/jobs.py`）、SSE 流式对话（`POST /api/v1/chat/stream`）、记忆合并/详情版本链、知识图谱数据接口与 FastAPI 自动托管 `frontend/dist`。
- [x] 完整独立前端 `E:\MemoryOS\frontend`（React 19 + TypeScript + Vite + Tailwind CSS + Framer Motion + Zustand + TanStack Query + D3.js + Markdown/KaTeX/代码高亮），11 大页面 + 7 步首次启动引导 + 7 步 ChatGPT 导入向导 + 浅/深双主题 + 右侧溯源抽屉 + `Ctrl+K` 快捷搜索。
- [x] Windows 一键启动（`启动拾忆.bat`、`停止拾忆.bat`、`环境检查与修复.bat`、`创建桌面快捷方式.bat`）与独立桌面软件封装工程（`desktop/memoryos_desktop.py`、`MemoryOS.spec`、`installer.iss`、`shiyi.ico`）。
- [x] 实测验证：`python -m pytest E:\MemoryOS\tests -v` **20/20 全部通过（21.84s）**；真实 `BAAI/bge-m3` + `Ollama qwen3.5:9b` / `deepseek-r1:8b` 验收通过（见 `docs/REAL_MODEL_TEST_REPORT.md`）；1k/10k/100k 合成压测通过（见 `docs/PERFORMANCE_REPORT.md`）；独立桌面程序 `dist/MemoryOS/MemoryOS.exe`（169.08 MB）与 Windows 安装包 `dist/installer/MemoryOS_Shiyi_Setup_0.2.0.exe`（45.28 MB）构建并实测剥离 Python/Node `PATH` 独立启动及重装数据保全通过。

### 已完成（Phase 3 第一批：产品化、无服务器 Local-First 架构、移动端与 Capacitor — 2026-12-17 实测通过）
- [x] **产品级品牌与 UI/UX 精修**：保留米白+低饱和青绿主色并加入秋叶金色强调色，新增独立 SVG 品牌标识 `ShiyiLogo`、四款梧桐叶专属头像 `ZhiqiuAvatar` 与各模型供应商官方风格 SVG Logo。
- [x] **开发者数据彻底分离与白名单隐私审计**：新增 `scripts/release_privacy_audit.py`，白名单扫描 89+ 个公开文件零密钥/零个人称呼/零数据文件通过；原开发者 `%LOCALAPPDATA%\MemoryOS\data` 完整保留不受影响。
- [x] **无服务器 Local-First 客户端引擎（`frontend/src/engine/`）**：实现 IndexedDB 本地独立存储（含 Local-First 同步信封）、客户端 CJK/EN BM25 与「往日的我」时间防火墙、客户端隐私守卫（零静默云端降级）、OpenAI-Compatible 直连流式对话、离线操作队列及局域网按需双向同步（`localDb.ts` / `localRetrieval.ts` / `localLlm.ts` / `syncClient.ts` / `localRouter.ts`）。
- [x] **8 步通用新用户初始化与硬件三档模式**：新增随机 AI 灵感取名、交流风格选择、硬件自动检测（`GET /api/v1/system/hardware`）与轻量/均衡/完全本地三档运行模式，内置各模型厂商官方申请指引。
- [x] **独立手机端五栏界面 + PWA + Capacitor 原生工程**：实现 `<768px` 底部五栏导航（首页 / 记忆 / 居中突出对话 / 时光 / 我的）、随手拍照与显式授权语音输入、`manifest.webmanifest` + `sw.js` 离线缓存、定制图标及完整 `frontend/android/` 与 `frontend/ios/` 原生工程（附 `docs/MOBILE_BUILD_GUIDE.md`）。
- [x] **后端局域网一次性配对与冲突保留同步（Schema v003）**：新增 `memoryos/sync/manager.py` 与 `/api/v1/sync/*`、来源拦截中间件；支持 5 分钟单次配对码（不含 API Key）、设备撤销与多设备并发编辑双版本保留。
- [x] **实测验证**：全量 **24 / 24 项测试全部通过**（含 Playwright 390×844 纯静态无服务器离线 IndexedDB 运行 → 局域网配对双向同步 → 关闭桌面端后手机继续离线浏览全流程实测），实测截图归档于 `docs/screenshots/mobile_01..05.png` 及 `01..11.png`。

- [x] **公开测试版打包与独立冒烟验收（v0.1.0 Beta）**：通过 `desktop/build_desktop.py` 完成打包前（111 文件）与打包后（7 文件）双次隐私零泄漏审计，生成 `dist/release_v0.1.0_beta/`（含 `MemoryOS-Setup-0.1.0.exe` 45.33 MB、`MemoryOS-Portable-0.1.0.zip` 64.85 MB、`SHA256SUMS.txt`、`README.txt`、`LICENSE`、`THIRD_PARTY_NOTICES.txt`、`CHANGELOG.md`）；并在无控制台 + 剥离 Python/Node `PATH` + 中文带空格路径下实测 `MemoryOS.exe --smoke-test` 通过（`rc=0`）；详报告见 `docs/PHASE3_BATCH1_REPORT.md`。

### 后续接力待办（Phase 3 第二～四批）
1. 在具备 JDK 17 + Android SDK 的环境中编译 `frontend/android/` 生成可安装测试 APK，并在真机验证。
2. 增加应用内可选界面锁屏密码交互、Capacitor 原生生物识别/SQLite 插件与局域网二维码图形渲染。
3. 补齐私人同步服务器 Docker Compose + PostgreSQL 多用户服务端隔离部署。
4. 扩展 Gemini / Claude / DeepSeek 历史记录专用导入适配器与年度回顾/时间胶囊提醒。

### 已知工程经验记录（便于后续模型接力）
- SQLite 中 `conversations` 与 `messages` 存在 `ON DELETE CASCADE` 外键约束：**严禁**对 `conversations` 使用 `INSERT OR REPLACE`（会导致重命名会话时级联删除子消息），必须使用 `INSERT ... ON CONFLICT(conversation_id) DO UPDATE SET ...`（已修复并通过集成测试）。
- Windows Anaconda 环境下 `faiss` 与 `torch` 同时加载可能触发 OpenMP（`libiomp5md.dll`）重复初始化冲突：`MemoryEvaluator._measure_vram_mb()` 仅在 `sys.modules` 已加载 `torch` 时读取显存，避免轻量 CPU 评测引入多余 DLL 冲突。
- 永久删除并物理压缩账本（`delete_memory_permanently(compact_ledger=True)`）须先写入审计日志，再执行 `ledger.compact()` 以确保 `manifest.json` 的 SHA-256 与压缩后文件完全一致。

### 后续接力重点（Phase 2—4）
1. 完善 React + TypeScript + Tailwind CSS 独立数字生活空间前端（11 大页面 + 记忆星图）。
2. 增加 PostgreSQL 仓储实现与 Neo4j 人物关系图谱同步器。
3. 接入真实音频/图片多模态预处理与定期自动备份守护任务。
4. 对接 ROS2 / ESP32 与语音模块，将 MemoryOS 接入实体伴侣机器人。
