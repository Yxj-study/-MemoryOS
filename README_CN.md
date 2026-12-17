# 拾忆 · MemoryOS

> **让记忆独立于模型，让经历跨越时间。**

**拾忆（MemoryOS）** 是一款本地优先（Local-First）、可长期维护、跨设备迁移、跨大模型使用的个人 AI 记忆空间。

无论未来更换电脑、手机、操作系统还是大语言模型，属于你的经历、对话、人物关系与个人成长轨迹都能完整保留并随时带走。

---

## 核心特性

- **完全属于你的独立记忆空间**：无需注册账号，不依赖开发者服务器，不内置开发者 API Key，不收集任何个人聊天记录与行为遥测。
- **无常驻服务器独立运行**：
  - **Windows 桌面端**：独立安装包 / 便携版（内置 FastAPI + SQLite + FAISS + 开放 JSONL 主账本，无需安装 Python / Node.js / Docker）。
  - **手机端（PWA / Capacitor Android & iOS）**：内置独立本地数据库（IndexedDB / 原生存储）、客户端 BM25 与时间防火墙检索、直连云端模型接口；**电脑关机或完全断网时照常独立记录、浏览与搜索**。
  - **局域网按需双向同步**：电脑端生成 5 分钟一次性配对码（不含任何 API Key），手机按需双向增量同步，并发编辑自动保留双版本不覆盖，随时一键撤销设备授权。
- **「往日的我」时间防火墙**：选择任意年份或日期，与基于当时真实记录构建的历史模拟人格对话；硬性约束 `known_at <= T` 且 `event_time <= T`，严禁事后回忆与未来信息泄漏，支持跨时空回信。
- **隐私边界与零静默降级**：
  - `private`（默认）与 `highly_sensitive` 记忆严禁未经授权上传云端；
  - 本地模型不可用时显式提示拒绝，**绝不静默降级至云端**；
  - Windows 端使用系统凭据管理器保存 API Key，导出包与日志强制剥离密钥；支持 AES-256-GCM 加密备份与 SHA-256 完整性校验。
- **适配普通电脑配置（三档运行模式）**：自动检测硬件，提供**轻量模式**（无独显/手机推荐）、**均衡模式**、**完全本地模式**（本机 Ollama）；不配置模型也能正常管理、检索与备份记忆。

---

## 快速安装

- **Windows 普通用户**：查看 [INSTALL.md](INSTALL.md)，下载 `MemoryOS-Setup-0.1.0.exe` 或 `MemoryOS-Portable-0.1.0.zip` 并核对 `SHA256SUMS.txt`。
- **手机端（PWA / Android / iOS）**：查看 [docs/MOBILE_BUILD_GUIDE.md](docs/MOBILE_BUILD_GUIDE.md)。
- **隐私与安全**：查看 [PRIVACY.md](PRIVACY.md) 与 [SECURITY.md](SECURITY.md)。
- **常见问题**：查看 [FAQ.md](FAQ.md)。
- **开发与发布**：查看 [ARCHITECTURE.md](ARCHITECTURE.md)、[CONTRIBUTING.md](CONTRIBUTING.md) 与 [RELEASE.md](RELEASE.md)。

---

## 开源许可

本项目采用 [MIT License](LICENSE) 开源；第三方开源组件说明见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。
