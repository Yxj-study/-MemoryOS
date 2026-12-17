# 更新日志（CHANGELOG）

所有显著变更均按时间记录于此。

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
