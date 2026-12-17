# 更新日志（CHANGELOG）

所有显著变更均按时间记录于此。

## [0.1.0-beta] - 2026-12-17（第三阶段第一批：多用户公开测试版、无服务器移动端与安全分发）

### 新增与重构
- **彻底分离开发者数据与公开软件**：新增白名单发布采集与自动隐私/密钥扫描器（`scripts/release_privacy_audit.py`），打包前后双次扫描，发现任何个人标识、API Key、`.env`、`.sqlite`、`.jsonl` 或日志即中止构建；原开发者本机个人数据目录完整保留不受影响。
- **无服务器 Local-First 独立客户端引擎（`frontend/src/engine/`）**：实现客户端 IndexedDB 持久化（带 Local-First 同步信封字段与内容哈希）、客户端 CJK/EN BM25 检索与「往日的我」硬时间防火墙、客户端隐私守卫（零静默云端降级）、OpenAI-Compatible 云端直连流式对话与离线操作队列——手机端与 PWA 在无 FastAPI 服务或电脑关机时可 100% 独立使用。
- **8 步通用新用户初始化与硬件三档适配**：面向所有新用户的空白空间初始化，支持自由命名与随机 AI 灵感取名、四款梧桐叶专属 SVG 头像与交流风格选择、硬件自动检测（`GET /api/v1/system/hardware`）与轻量/均衡/完全本地三档运行模式，内置智谱 GLM / DeepSeek / 通义千问 / OpenAI / Ollama 官方申请指引。
- **独立手机端交互与 PWA / Capacitor 原生工程**：实现 `<768px` 底部五栏导航（首页 / 记忆 / 突出对话按钮 / 时光 / 我的）、随手拍照与显式授权语音输入、PWA `manifest.webmanifest` + `sw.js` 离线缓存与定制图标，并生成同步完整的 Capacitor Android（`frontend/android/`）与 iOS（`frontend/ios/`）原生工程。
- **局域网一次性配对与冲突保留双向同步（Schema v003）**：新增 `memoryos/sync/manager.py` 与 `/api/v1/sync/*` 接口，支持 5 分钟单次配对码（不含 API Key）、可撤销设备令牌、并发修改双版本冲突保留与非信任来源（Origin）拦截。
- **公开测试版 Windows 分发包与全套文档**：生成 `MemoryOS-Setup-0.1.0.exe`、`MemoryOS-Portable-0.1.0.zip`、`SHA256SUMS.txt`、`PRIVACY.md`、`INSTALL.md`、`FAQ.md`、`README_CN.md`、`CONTRIBUTING.md`、`RELEASE.md`、`LICENSE`、`THIRD_PARTY_NOTICES.txt` 与 `docs/MOBILE_BUILD_GUIDE.md`。
- **实测验证**：全量 24 / 24 项后端、隐私安全、同步冲突、跨用户隔离及 Playwright 桌面端 + 390×844 无服务器离线移动端双向同步与关机续用实测通过；Android APK（缺 JDK 17/Android SDK）与 iOS IPA（缺 macOS/Xcode）明确标记为待对应 SDK 环境构建验证。

## [0.2.1] - 2026-12-17（第二阶段真实使用验收与桌面安装包交付）

### 新增与交付
- **独立 Windows 桌面程序与安装包**：使用 PyInstaller + Edge WebView2 + `pystray` 系统托盘封装 `dist/MemoryOS/MemoryOS.exe`（169.08 MB），并通过 Inno Setup 6.7.3 编译独立 Windows 安装程序 `dist/installer/MemoryOS_Shiyi_Setup_0.2.0.exe`（45.28 MB）；统一开发版与安装版默认数据目录为 `%LOCALAPPDATA%\MemoryOS\data`；实测在剥离 Python/Node.js 的 `PATH` 环境下独立启动及重装数据保全均通过。
- **自动记忆引擎升级（Schema v002）**：新增 `extraction_reason`（AI 为什么记住了这条信息）与 `subject_scope`（`self` / `other` / `quoted`），过滤无意义寒暄（含多子句寒暄）与纯记忆查询提问，持久化每条回答引用的 `retrieved_memories` 列表，并在右侧详情抽屉与对话确认卡片直接展示。
- **真实模型与规模压测验收**：
  - 真实 `BAAI/bge-m3`（1024 维）+ 真实 `Ollama qwen3.5:9b` & `deepseek-r1:8b` 验收：7 大核心记忆问题 7/7 命中且附带 `memory_id` 溯源，6 大边界场景（未知诚实拒答、冲突更新、永久删除、2024 vs 2026 零未来泄漏、真实跨模型热切换与重启持久性）全部通过；智谱 GLM 云端真实调用明确标记为待验证。
  - 1,000 / 10,000 / 100,000 合成记忆规模压测：10 万条规模下冷启动 `135.78 ms`、P95 检索延迟 `134.47 ms`、内存 `215.48 MB`、8 线程并发 WAL 0 锁冲突、0 重复索引。
- **完整中文交付文档**：[USER_GUIDE.md](docs/USER_GUIDE.md)、[REAL_MODEL_TEST_REPORT.md](docs/REAL_MODEL_TEST_REPORT.md)、[PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md)、[KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)。

### 修复
- 修复 Windows 开启系统代理时 `OllamaProvider` 误将 `127.0.0.1:11434` 走代理导致本地模型不可用的问题（强制 `trust_env=False`）。
- 修复 Windows `faiss` 与 `torch` 共存时的 OpenMP 冲突（`KMP_DUPLICATE_LIB_OK=TRUE`）。
- 修复 10 万级规模下先 SQLite `LIMIT 2000` 再过滤 FAISS 导致早期记忆召回盲区的问题。
- 修复批处理 `.bat` 换行符与 `WindowsApps\python.exe` 假占位路径问题。

## [0.2.0] - 2026-12-17（Phase 2 完整可视化空间与 Windows 一键启动）

### 新增
- **独立现代化前端（`frontend/`）**：基于 React + TypeScript + Vite + Tailwind CSS + Framer Motion + Zustand + TanStack Query + D3.js 构建，支持默认暖白/青绿浅色模式与深灰蓝深色模式、折叠侧边栏、右侧记忆溯源/版本详情抽屉、`Ctrl+K` 全局检索与 7 步首次启动引导。
- **11 大完整业务页面**：首页（动态问候、大输入框、那年今日/未完成愿望/值得回顾，零假数据）、AI 对话（SSE 流式输出、Markdown/LaTeX/代码高亮、引用溯源、候选记忆确认/拒绝、临时对话）、我的记忆（卡片/列表/时间线三视图、多维筛选、纠错版本链与多条合并）、人生时间轴（里程碑与成长轨迹）、往日的我（时间滑块、历史快照、出处溯源与跨时空回信）、共同记忆（AI 身份演变与专题记忆册）、D3 交互式记忆星图、收藏夹、数据管理（7 步 ChatGPT ZIP/JSON 安全导入向导 + 加密导出/上传恢复/完整性校验/索引重建/账本压缩）、模型设置（可视化多供应商配置 + 系统凭据库安全存密钥 + Embedding 显存监控）与系统设置。
- **安全与后端增强**：新增操作系统凭据库密钥管理（`security/secrets.py`）、防 Zip Slip 与防 512MB Zip Bomb 安全解压与可暂停/取消/续传的导入任务引擎（`importers/jobs.py`）、FastAPI 静态托管 `frontend/dist`。
- **Windows 一键启动与桌面软件封装**：新增 `启动拾忆.bat`、`停止拾忆.bat`、`环境检查与修复.bat`、`创建桌面快捷方式.bat` 以及 PyInstaller + Edge WebView2 + Inno Setup 安装包工程（`desktop/`）。
- **测试与截图验证**：新增第二阶段后端集成测试与 Playwright 真实 Microsoft Edge 浏览器全流程 E2E 测试，全量 **19 / 19 项测试全部通过**，10 张实际页面截图归档于 `docs/screenshots/`。

### 修复
- 修复 `MemoryDatabase.upsert_conversation()` 使用 `INSERT OR REPLACE` 在重命名会话时触发外键 `ON DELETE CASCADE` 删除消息的隐患，改为 `ON CONFLICT DO UPDATE`。

## [0.1.0] - 2026-12-17（Phase 1 MVP）

### 新增
- 初始化独立项目 `E:\MemoryOS`（MemoryOS — 拾忆）及 8 份核心架构与协作文档。
- 实现开放主账本（UTF-8 JSONL + Tombstone + 压缩 + SHA-256 清单）与 SQLite 派生存储及迁移脚本。
- 实现严格隐私守卫（`private` / `highly_sensitive` 仅走本地，禁止本地失败时自动降级云端）、AES-256-GCM 加密备份与提示词注入隔离。
- 实现解耦模型层（OpenAI Compatible 适配 GLM/DeepSeek/Qwen + 本地 Ollama + BGE-M3 懒加载 + BGE-Reranker 按需加载）。
- 实现混合检索与遗忘衰减管线（时间/实体识别 + FAISS 原子重建/回滚 + CJK/EN BM25 + RRF + 重要性/遗忘衰减/回忆增益/置顶加权）。
- 实现自动记忆提取、去重、事实/推断分离与不可覆写冲突版本链。
- 实现独立 AI 身份档案与演变版本记录。
- 实现核心特色功能 **「往日的我（Past Self）」**：硬性 `known_at <= T & event_time <= T` 时间防火墙、年度人格快照、历史溯源对话与跨时空回信。
- 实现完整 ChatGPT `conversations.json`（含树状分支、时间戳、附件与标题）及 JSON/JSONL/MD/TXT/PDF/Word 导入器，支持预览、去重与断点续传。
- 实现完整 CLI 工具（`backup / restore / export / import / migrate / verify / rebuild-index / compact / status / serve`）及 FastAPI 后端与温暖暗色系个人记忆空间 Web 界面。
- 实现可量化记忆评测模块（Recall@K / MRR / NDCG / 时间准确率 / 泄漏率 / 冲突检测率 / P95 / 资源占用），空数据集显式报错拒绝虚构指标。
- 实测验证：`pytest` 9 个测试模块共 **16 项测试全部通过（16 passed in 3.01s，0 warnings）**，包含：
  - 「往日的我」时间泄漏专项测试（2036 年导入的 2026 原始聊天对 2026 快照可见，2036 事后回忆与未来事件/关系 0 泄漏，跨时空回信单向关联不回漏）
  - 空白目录模拟换电脑迁移测试（AES-256-GCM 加密导出无明文密钥、全新空白目录恢复、对话/记忆/关系/AI档案/快照/媒体与检索结果 100% 一致）
  - 损坏包校验拦截与原数据回滚测试、FAISS 索引丢失重建测试、Embedding 维度（256→384）原子切换与失败保护测试、LLM 跨提供方热切换测试、隐私零静默云端降级测试、CLI 全生命周期测试。
