# MemoryOS（拾忆）数据迁移与备份恢复规范（MIGRATION）

## 1. 开放主账本目录规范

所有长期数据保存在单一可移植数据目录 `DATA_DIR` 下（无任何硬编码盘符或绝对路径）：

```text
DATA_DIR/
├── manifest.json               # 数据格式版本、文件清单、SHA-256 校验值、模型元信息
├── ledger/                     # 【唯一真相源 - 开放 UTF-8 纯文本】
│   ├── conversations.jsonl     # 原始对话元数据（含分支树结构）
│   ├── messages.jsonl          # 原始消息记录（完整保留角色、时间、附件关联）
│   ├── memories.jsonl          # 结构化记忆及其版本链
│   ├── relations.jsonl         # 人物实体与关系
│   ├── identity.jsonl          # AI 身份档案演变记录
│   ├── snapshots.jsonl         # 「往日的我」年度/时期快照
│   ├── tombstones.jsonl        # 永久删除标记（压缩后物理清除）
│   └── audit.jsonl             # 操作与隐私审计日志
├── media/                      # 媒体附件（按相对路径 + SHA-256 引用）
├── db/                         # 【派生层】SQLite 数据库（可从 ledger/ 完全重建）
│   └── memoryos.db
└── indexes/                    # 【派生层】FAISS 向量索引与元数据（可随时重建）
    ├── faiss.index
    └── index_meta.json         # embedding_model, dimension, id_map, created_at
```

---

## 2. 3-2-1 备份策略与一键数字记忆包

支持 3 份副本、2 种介质、1 份异地加密备份：
- **本地完整/增量备份**（`memoryos backup`）
- **移动硬盘同步备份**（指定外部目标路径）
- **用户授权加密云端包**（`memoryos export --encrypt`，使用 AES-256-GCM + Scrypt 密钥派生，**严禁明文打包任何 API 密钥**）

### 数字记忆包内容清单
1. `manifest.json`（含全文件 SHA-256 校验与 `schema_version`）
2. `ledger/*.jsonl`（全部开放格式原始对话、记忆、关系、人格、快照）
3. `media/*`（媒体文件）
4. `RECOVERY_GUIDE.md`（人类可读的离线恢复说明，即使没有 MemoryOS 软件也能按文档读出全部记忆）
5. 可选：`db/memoryos.db`（加速恢复；若损坏或版本过旧可自动从 `ledger/` 重建）

---

## 3. CLI 迁移命令全集

| 命令 | 功能说明 |
| :--- | :--- |
| `memoryos backup` | 执行完整备份或增量备份（记录水位线），生成 SHA-256 清单 |
| `memoryos restore` | 校验包完整性 → 事务性临时目录解包 → 失败自动回滚 → 原子切换 |
| `memoryos export` | 一键导出完整数字记忆包（支持 `--encrypt` AES-256-GCM 加密） |
| `memoryos import` | 导入 ChatGPT 导出包、JSON/JSONL、Markdown、TXT、PDF、Word 或记忆包 |
| `memoryos migrate` | 检查并升级 SQLite Schema 与主账本格式版本（幂等、可回滚） |
| `memoryos verify` | 校验文件存在性、SHA-256 完整性、账本与数据库一致性及索引维度 |
| `memoryos rebuild-index` | 从主账本/数据库重新生成向量索引，支持更换 Embedding 模型与维度自动切换 |

---

## 4. 更换 Embedding 与 LLM 的安全切换协议

### 更换 Embedding 模型（零停机、可回滚）
1. 读取 `indexes/index_meta.json`，检测新模型名称与向量维度是否与旧索引一致；
2. 保留旧索引在原路径不动，在 `indexes/.staging/` 目录下重新计算全部活跃记忆向量；
3. 对影子索引执行自检（向量条数、维度、抽样检索验证）；
4. 验证通过后将旧索引备份至 `indexes/.backup/`，原子替换新索引；
5. 若任一步骤失败，自动清理 `.staging/`，原有索引与服务丝毫不受影响。

### 永久删除与账本压缩（Tombstone & Compaction）
- 用户发起永久删除时：立即从 SQLite 与 FAISS 删除，并向 `ledger/tombstones.jsonl` 追加删除标记；
- 执行账本压缩（`compact`）时：重写相关 `ledger/*.jsonl` 物理剔除已删除记录，同步刷新 `manifest.json` SHA-256，并在下次备份轮转时按保留策略清理过期旧备份。
