# MemoryOS — 拾忆

> **一个面向数十年生命周期、可跨设备迁移、可跨模型演进、支持「往日的我」时间胶囊对话的个人 AI 记忆操作系统。**

---

## 快速开始（普通用户零命令行方案）

### 方式一：Windows 一键双击启动（推荐）

1. 在 `E:\MemoryOS` 中双击 **`创建桌面快捷方式.bat`**，即可在桌面生成带专属图标的 **「拾忆」** 图标；
2. 以后直接双击桌面 **「拾忆」** 图标（或双击 **`启动拾忆.bat`**），程序会自动：
   - 检测端口冲突并绑定本地回环地址 `127.0.0.1`（禁止外部未授权访问）
   - 检测是否已在运行，避免重复启动
   - 等待后端健康检查通过后，自动以独立无地址栏应用窗口打开「拾忆」
   - 首次打开自动进入 **7 步新手初始化向导**（称呼、AI 名称、模型配置与连接测试、历史记录导入）
3. 如需关闭后台服务，双击 **`停止拾忆.bat`**；如遇到环境问题，双击 **`环境检查与修复.bat`**。

### 方式二：打包为独立 Windows 桌面软件（`MemoryOS.exe` + 安装包）

```powershell
# 安装桌面封装依赖（PyInstaller + Edge WebView2）
pip install pyinstaller pywebview

# 一键构建前端并打包独立 MemoryOS.exe
python E:\MemoryOS\desktop\build_desktop.py
```

随后可使用 Inno Setup 编译 `desktop\installer.iss` 生成 Windows 安装包（支持桌面快捷方式、可选开机自启、软件升级完整保留 `%LOCALAPPDATA%\MemoryOS\data` 用户记忆、卸载时询问是否保留记忆）。

---

## 核心特性（Phase 1 + Phase 2 已实现并实测）

- **温暖简约的独立前端空间（React + TypeScript + Tailwind + Framer Motion + D3.js）**：
  - 默认暖白/低饱和青绿浅色模式 + 深灰蓝/柔和高光深色模式，支持折叠侧边栏、右侧记忆溯源抽屉与 `Ctrl+K` 全局快捷搜索。
  - **11 大完整功能页面**：首页（动态问候、大输入框、那年今日/未完成愿望，零假数据）、AI 对话（SSE 流式输出、Markdown/LaTeX/代码高亮、引用溯源、候选记忆确认/拒绝、临时对话）、我的记忆（卡片/列表/时间线三视图、多维筛选、非破坏性纠错与合并）、人生时间轴（里程碑与成长轨迹）、**「往日的我」时间胶囊**（时间滑块、时代快照、出处溯源、跨时空回信）、共同记忆（独立 AI 身份演变与专题记忆册）、**交互式 D3 记忆星图**、收藏夹、**数据管理（含 7 步 ChatGPT ZIP/JSON 安全导入向导）**、**图形化模型设置（API Key 仅存 Windows 凭据管理器）** 与系统设置。
- **开放主账本优先（Canonical Open Ledger）**：所有原始对话、结构化记忆、人物关系、AI 身份档案、时代快照均以 UTF-8 `JSONL` 开放格式持久化；SQLite 与 FAISS 均为可随时重建的派生索引，即使数十年后底层组件停更，原始记忆仍 100% 可读。
- **7 类分层记忆 + 精细时间语义**：工作 / 情景 / 语义 / 情感 / 关系 / 目标 / 成长记忆，区分用户明确陈述（`user_stated`）与模型推断（`model_inferred`），同时记录 `event_time`、`source_created_at`、`imported_at`、`known_at`、`valid_from/valid_to`，支持冲突保留历史版本、类人遗忘衰减、置顶、纠正与永久删除（含账本压缩）。
- **「往日的我（Past Self）」时间胶囊**：按任意历史截止日期施加**硬性时间防火墙**（`known_at <= T` 且 `event_time <= T`），同步隔离记忆、摘要、关系、画像与缓存，生成年度人格快照并支持带溯源的历史对话与**跨时空回信**（将多年后的愿望实现进展链接回当年的目标记忆）。
- **独立 AI 身份档案**：将 AI 名称、性格、称呼习惯、共同经历、特殊表达习惯与历史模型版本独立于模型权重保存，切换大模型时保持风格与关系连续性，且明确区分模拟人格与真实意识。
- **完整 ChatGPT 与多格式导入**：完整解析 ChatGPT `conversations.json`（消息时间戳、角色、对话树分支、附件关联、标题与多轮上下文），同时支持 JSON/JSONL、Markdown、TXT、PDF、Word，具备导入预览、SHA-256 去重、增量断点续传、原始数据保留及提示词注入隔离。
- **混合检索与模型彻底解耦**：FAISS + BM25 + RRF 融合 + 可选 BGE-Reranker + 重要性/时间衰减/回忆加权；通过配置自由切换云端 OpenAI Compatible API（智谱 GLM / DeepSeek / Qwen）与本地 Ollama；更换 Embedding 模型时自动检测维度、影子重建并在验证通过后原子切换（失败回滚）。
- **严格隐私防线**：私密/高度敏感记忆强制本地处理，**本地模型不可用时严禁自动降级发送至云端**。
- **一键数字记忆包与跨设备迁移**：`memoryos backup / restore / export / import / migrate / verify / rebuild-index`，支持 AES-256-GCM 加密导出、SHA-256 完整性校验、恢复失败自动回滚，绝不打包明文 API 密钥。
- **可量化 RAG 评测体系**：内置 Recall@K、MRR、NDCG、时间检索准确率、历史信息泄漏率、事实冲突检测率、无依据回答率、检索延迟 P95、内存与显存监控。

---

## 快速开始

### 1. 环境准备（Windows 11 / Linux，Python 3.12）

```bash
cd E:\MemoryOS
pip install -e .
copy .env.example .env
copy config\memoryos.example.yaml config\memoryos.yaml
```

> 在 `.env` 中配置你的模型 API 密钥（严禁写入代码或提交到 Git）。

### 2. 启动后端服务（FastAPI + 内置温暖深色预览界面）

```bash
memoryos serve --host 127.0.0.1 --port 8080
```

打开浏览器访问 `http://127.0.0.1:8080` 查看「拾忆」Web 界面，访问 `http://127.0.0.1:8080/docs` 查看交互式 OpenAPI 文档。

### 3. 常用 CLI 命令

```bash
# 查看系统健康与配置状态
memoryos status

# 导入 ChatGPT conversations.json（支持 --dry-run 预览）
memoryos import chatgpt path\to\conversations.json --dry-run
memoryos import chatgpt path\to\conversations.json

# 完整备份 / 加密导出数字记忆包
memoryos backup --output backups\full_backup.zip
memoryos export --output exports\memory_pack.memos --encrypt

# 校验备份或当前数据目录完整性
memoryos verify --path backups\full_backup.zip

# 在新电脑空白目录中恢复并重建索引
memoryos restore backups\full_backup.zip --target D:\NewMemoryOSData
memoryos rebuild-index --data-dir D:\NewMemoryOSData

# 跨版本数据库升级与一键迁移
memoryos migrate --data-dir D:\NewMemoryOSData
```

### 4. 运行自动化测试（含模拟换电脑与时间泄漏测试）

```bash
pytest -v
```

---

## 文档导航

| 文档 | 内容说明 |
| :--- | :--- |
| [USER_GUIDE.md](docs/USER_GUIDE.md) | 零命令行中文图形化普通用户使用手册（配全流程实测截图） |
| [REAL_MODEL_TEST_REPORT.md](docs/REAL_MODEL_TEST_REPORT.md) | 真实 Ollama（qwen3.5:9b / deepseek-r1:8b）与 BGE-M3 验收报告 |
| [PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md) | 1,000 / 10,000 / 100,000 合成记忆规模性能与稳定性压测报告 |
| [KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) | 已知问题、客观边界与待验证项目清单 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 系统分层架构、技术选型理由、8GB 显存调度与 API 设计 |
| [MEMORY_DESIGN.md](MEMORY_DESIGN.md) | 7 层记忆模型、时间字段体系、遗忘衰减、冲突版本与「往日的我」防泄漏设计 |
| [MIGRATION.md](MIGRATION.md) | 开放主账本格式、3-2-1 备份、数字记忆包结构与跨设备/跨模型迁移协议 |
| [SECURITY.md](SECURITY.md) | 隐私分级、零云端降级铁律、加密方案、提示词注入隔离与数字遗产策略 |
| [ROADMAP.md](ROADMAP.md) | 第一至第四阶段演进路线图与具身智能扩展规划 |
| [CHANGELOG.md](CHANGELOG.md) | 版本演进与实测记录 |
| [AGENTS.md](AGENTS.md) | 面向未来 AI/人类协作者的长期交接与开发约束指南 |
