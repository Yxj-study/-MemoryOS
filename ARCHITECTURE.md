# MemoryOS（拾忆）系统架构设计（ARCHITECTURE）

## 1. 设计目标与第一原则

MemoryOS 的目标使用周期为**数十年**，因此在架构权衡上遵循以下不可动摇的原则：

1. **数据主权与开放持久优先**：纯文本开放主账本（Canonical JSONL Ledger）是系统唯一真相源（Source of Truth）；SQLite、FAISS、BM25、未来 PostgreSQL/Neo4j 均为可丢弃、可重建的派生层。
2. **模块彻底解耦**：LLM、Embedding、Reranker、Storage、VectorIndex、Importer、Embodied 均通过抽象基类（ABC）定义契约，任何组件可独立替换。
3. **8GB 显存友好**：针对 RTX 4070 Laptop 8GB 限制，采用 CPU/GPU 自动检测、按需懒加载、显存卸载与“云端常规 + 本地私密”混合路由。
4. **隐私零越界**：`private` / `highly_sensitive` 数据默认走本地通道；本地模型不可用时直接拒绝并返回清晰错误，**严禁自动降级至云端**。
5. **时间视角零泄漏**：面向「往日的我」，在检索、画像、关系、摘要、缓存与提示词全链路执行硬性时间截断。

---

## 2. 分层系统架构

```text
+-------------------------------------------------------------------------+
|  交互接入层 (Interface Layer)                                           |
|  FastAPI REST API  |  Typer CLI (memoryos ...)  |  Web UI / Future React |
|  [预留] ASR / TTS / Vision / Camera / ROS2 / ESP32 / MCP                |
+-----------------------------------+-------------------------------------+
                                    v
+-------------------------------------------------------------------------+
|  业务编排层 (Application & Memory Services)                             |
|  Chat & MemoryService  |  AutoExtractor (去重/冲突/版本链)              |
|  AIIdentityManager     |  PastSelfEngine (时间防火墙/年度快照/跨时空回信)|
|  MigrationManager      |  MemoryEvaluator (Recall/MRR/NDCG/泄漏率)      |
+-----------------------------------+-------------------------------------+
                                    v
+-------------------------------------------------------------------------+
|  隐私与检索引擎层 (Privacy Guard & Hybrid Retrieval)                    |
|  PrivacyGuard (分级路由/禁降级) | InjectionGuard (导入文档指令隔离)     |
|  QueryParser (时间/实体识别) -> FAISS + BM25 -> RRF -> Reranker         |
|  -> ForgettingScorer (重要性/时间衰减/回忆增益/置顶)                    |
+-----------------------------------+-------------------------------------+
                                    v
+-------------------------------------------------------------------------+
|  模型提供方抽象层 (Provider Layer - 配置文件热切换，零硬编码)           |
|  LLMProvider: OpenAICompatible (GLM/DeepSeek/Qwen) | Ollama | Mock      |
|  EmbeddingProvider: BGE-M3 (Lazy GPU/CPU) | HashFallback (CI/离线轻量)  |
|  RerankerProvider: BGE-Reranker (On-Demand) | NoOp                      |
+-----------------------------------+-------------------------------------+
                                    v
+-------------------------------------------------------------------------+
|  双层持久化层 (Storage Layer)                                           |
|  [唯一真相源] Canonical Open Ledger (UTF-8 JSONL + Tombstone + Manifest)|
|  [派生加速层] SQLite (WAL, Schema Migrations, 预留 PostgreSQL 适配)     |
|  [派生索引层] FAISS Index + Model/Dim Metadata (支持原子切换与回滚)     |
+-------------------------------------------------------------------------+
```

---

## 3. 技术选型与理由

| 模块 | 选型 | 理由与演进路径 |
| :--- | :--- | :--- |
| 后端框架 | FastAPI + Pydantic v2 | 原生异步、强类型校验、自动 OpenAPI 文档，便于前后端及机器人多端接入 |
| 主真相源 | UTF-8 JSONL + SHA-256 清单 | 无需任何专有引擎即可用任意文本编辑器阅读，天然适配数十年保存与 Git/3-2-1 备份 |
| 关系数据库 | SQLite（WAL 模式） | 零运维、单文件便携、强 ACID 事务；仓储接口抽象预留 PostgreSQL 迁移能力 |
| 向量检索 | FAISS（IndexFlatIP） | 个人数十万条记忆量级下精确内积检索在毫秒级，零外部服务依赖、随时重建 |
| 关键词检索 | BM25（CJK 分词 + 英文词元） | 精准命中人名、地名、年份、专业术语，弥补向量召回短板 |
| 混合融合 | Reciprocal Rank Fusion (RRF) | 免调参融合不同量纲得分，稳定优于单一通道 |
| Embedding | 本地 BGE-M3（懒加载） | 中英文与多语言语义表征顶尖，本地运行保障私密记忆不出本机 |
| Reranker | BGE-Reranker（按需加载） | 高精度重排，支持配置开关与用后释放，避免挤占 8GB 显存 |
| 模型接入 | OpenAI Compatible + Ollama | 一套协议无缝切换智谱 GLM、DeepSeek、Qwen 与本地 Ollama |
| 加密迁移 | AES-256-GCM + Scrypt | 工业标准认证加密，防止备份文件被篡改或离线破解 |
| 命令行工具 | Typer | 一键执行备份、恢复、迁移、校验与索引重建，不依赖前端即可完成灾难恢复 |

---

## 4. 目录结构

```text
E:\MemoryOS\
├── config/                     # 模型与人格配置示例（不含密钥）
├── memoryos/
│   ├── config.py               # 分层配置加载（YAML + .env）
│   ├── domain/                 # 枚举与 Pydantic 领域模型
│   ├── storage/                # 开放主账本 + SQLite 仓储 + SQL 迁移脚本
│   ├── security/               # 隐私守卫、AES-256-GCM 加密、提示词注入隔离
│   ├── providers/              # LLM / Embedding / Reranker 解耦实现
│   ├── retrieval/              # FAISS（原子重建）+ BM25 + 遗忘曲线 + 混合召回管线
│   ├── memory/                 # 自动提取、冲突版本、AI 身份档案、「往日的我」引擎
│   ├── importers/              # ChatGPT 树状导出解析 + 多格式文档导入
│   ├── migration/              # 备份、加密数字记忆包、恢复回滚、迁移、校验
│   ├── evaluation/             # Recall@K / MRR / NDCG / 泄漏率 / P95 评测器
│   ├── embodied/               # 语音/视觉/ROS2/ESP32/MCP 预留抽象接口
│   ├── api/                    # FastAPI 路由与温暖深色 Web 控制台
│   └── cli/                    # `memoryos` 命令行入口
└── tests/                      # 单元、集成、隐私、时间泄漏与模拟换电脑测试
```

---

## 5. 核心 REST API 概览

| 路径 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/health` | GET | 健康检查、存储目录、当前模型与索引维度 |
| `/api/v1/chat` | POST | 带长期记忆检索、隐私路由与可选自动提取的对话 |
| `/api/v1/memories` | GET / POST | 分页查询（支持按类型、隐私级别、时间、置顶过滤）与手动创建记忆 |
| `/api/v1/memories/{id}` | PATCH / DELETE | 修正记忆（保留版本链）、置顶/取消置顶、永久删除（含账本删除标记） |
| `/api/v1/memories/search` | POST | 混合检索（支持 `as_of_time` 时间截断、隐私过滤、来源溯源） |
| `/api/v1/timeline` | GET | 按年份/月份聚合的人生时间轴视图 |
| `/api/v1/past-self/snapshot` | POST | 构建指定年份/截止日期的「往日的我」只读人格快照 |
| `/api/v1/past-self/chat` | POST | 与指定时期的「往日的我」对话（强制时间防火墙 + 原始出处） |
| `/api/v1/past-self/reply` | POST | 跨时空回信：将当下愿望进展沉淀为成长记忆并关联历史目标 |
| `/api/v1/identity` | GET / PUT | 查看与演进独立 AI 身份档案（保留版本历史） |
| `/api/v1/relations` | GET / POST | 人物实体与关系图谱查询/维护 |
| `/api/v1/import/chatgpt` | POST | ChatGPT `conversations.json` 导入（支持 dry-run 预览与去重） |
| `/api/v1/models` | GET / PUT | 查看与运行时切换云端/本地模型配置 |
| `/api/v1/migration/backup` | POST | 触发完整/增量备份或加密数字记忆包导出 |
| `/api/v1/evaluation/run` | POST | 基于真实标注测试集运行检索/时间/泄漏率评测 |
