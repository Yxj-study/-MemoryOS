# MemoryOS（拾忆）记忆系统设计（MEMORY_DESIGN）

## 1. 七层记忆分类体系

| 类型（`memory_type`） | 语义定位 | 典型示例 |
| :--- | :--- | :--- |
| `working`（工作记忆） | 当前会话短期滑动窗口上下文 | 本轮对话未完话题 |
| `episodic`（情景记忆） | 具体时间地点发生的个人经历 | “2026年12月完成硕士论文初稿” |
| `semantic`（语义记忆） | 个人背景、稳定知识、长期偏好 | “擅长交通仿真与大模型RAG工程” |
| `emotional`（情感记忆） | 用户主动表达的情绪与内心感受 | “临近毕业对求职和论文答辩感到焦虑” |
| `relationship`（关系记忆） | 家人、朋友、导师等人物及互动 | “林老师指导我的课题研究” |
| `goal`（目标记忆） | 短期任务与长期人生愿望 | “毕业后亲手做一个能陪聊的小机器人” |
| `growth`（成长记忆） | 认知、观点与人生阶段的演变对比 | “2036年回头看2026年对AI意识的理解变化” |

---

## 2. 完整时间维度与溯源字段

每条记忆除 `memory_id`、`content`、`summary`、`importance`、`confidence`、`source_id`、`related_entities`、`tags`、`version` 外，强制区分以下 6 个时间字段：

| 字段 | 含义 | 用途 |
| :--- | :--- | :--- |
| `event_time` | 事件实际发生时间 | 人生时间轴排序、时间范围检索 |
| `source_created_at` | 原始聊天/文档产生时间 | 区分“2026年的原始记录”与“2036年的事后追忆” |
| `imported_at` | 资料导入 MemoryOS 的时间 | 导入审计与增量同步，**不作为历史可见性限制** |
| `known_at` | 用户在历史上能够获知该信息的最早时间 | **「往日的我」防未来信息泄漏核心判据** |
| `created_at` / `updated_at` | 记忆记录创建与更新时间 | 系统审计与版本追踪 |
| `valid_from` / `valid_to` | 事实有效期起止 | 支持变化型事实（如居住城市、工作单位）的历史回溯 |

### 关键时间规则示例
- **2036 年导入的 2026 年 ChatGPT 聊天记录**：`source_created_at = 2026-06-10`、`event_time = 2026-06-10`、`known_at = 2026-06-10`、`imported_at = 2036-03-01`。该记录**允许**被 2026 年的「往日的我」使用！
- **2036 年写的日记“回想 2026 年我当时真幼稚，后来 2029 年我去了上海”**：`event_time = 2026-06-10`，但 `source_created_at = 2036-05-01`、`known_at = 2036-05-01`。当查询 `as_of_time = 2026-12-31` 时，由于 `known_at > 2026-12-31`，**严格屏蔽，绝不泄漏未来认知！**

---

## 3. 事实 vs 推断分离与冲突版本链

- `origin_kind`:
  - `user_stated`：用户明确陈述的事实，默认 `status = active`。
  - `model_inferred`：模型从对话中归纳的推断，默认标记 `status = pending_review`，**严禁未经用户确认即作为确定事实覆盖旧记忆**。
- **冲突处理**：当检测到新旧记忆在相同实体/主题上冲突（例如目标变更、偏好转变、工作变动），旧记录的 `valid_to` 置为新事实生效时间、`status = superseded`，新记录通过 `supersedes_id` 指向旧记录、`version = old.version + 1`，完整保留历史轨迹。

---

## 4. 记忆生命周期与类人遗忘机制

```text
原始输入/导入
  -> [不可信内容隔离] -> 自动/手动提取 -> 去重与冲突检测
  -> 写入主账本 (JSONL) -> 同步 SQLite + FAISS + BM25
  -> 检索命中 -> recall_count += 1, last_recalled_at = now (强化权重)
  -> 长期未访问 -> 时间衰减降低召回权重 (原始记录永久保留)
  -> 用户纠错 -> 新版本 supersede 旧版本
  -> 用户置顶 -> pinned=True (豁免衰减，保持高优先级)
  -> 用户永久删除 -> 写入 Tombstone 删除标记 -> 从索引剔除 -> 账本压缩物理清除
```

### 综合排序得分公式

对于通过时间与隐私过滤的候选记忆 $m$，最终重排得分为：

$$\text{Score}(m) = w_{\text{rel}} \cdot s_{\text{rel}}(m) + w_{\text{imp}} \cdot \text{importance}(m) + w_{\text{rec}} \cdot \text{Decay}(m) + w_{\text{freq}} \cdot \text{Boost}(m) + w_{\text{pin}} \cdot \mathbb{I}[\text{pinned}(m)]$$

其中：
- 遗忘衰减 $\text{Decay}(m) = \exp\left(-\frac{\Delta t_{\text{days}}}{H \cdot (1 + 2 \cdot \text{importance}(m))}\right)$，重要记忆半衰期显著更长；
- 回忆增益 $\text{Boost}(m) = \frac{\ln(1 + \text{recall\_count}(m))}{\ln(1 + 20)}$，经常被回忆的记忆自动上浮；
- 置顶记忆豁免衰减。

---

## 5. 「往日的我（Past Self）」防未来信息泄漏设计

当指定 `cutoff_time = T` 时，系统同时锁死 **5 道防线**：
1. **记忆层**：仅允许 `known_at <= T` 且 `event_time <= T` 且 `valid_from <= T`（若旧版本在 `T` 时刻有效，哪怕后来被 `T` 之后的新版本取代，依然在 `T` 时刻可见！）。
2. **原始对话层**：仅允许 `message.timestamp <= T` 且 `source_created_at <= T`。
3. **人物关系层**：仅纳入 `known_at <= T` 的关系记录。
4. **快照与缓存层**：快照按 `(cutoff_time, ledger_watermark)` 独立键控，绝不复用当前全局用户画像。
5. **系统提示词层**：明确限定时间锚点 `T`、注入当年快照与溯源证据、禁止虚构未记录经历、明确声明为基于历史记录构建的模拟人格。

---

## 6. 独立 AI 身份档案（AI Identity Archive）

独立于模型权重存储于 `ledger/identity.jsonl` 及 SQLite `ai_identity_versions` 表，包含：
- `ai_name`、`created_at`、`persona_description`、`language_style`、`humor_level`
- `user_address`（称呼习惯）、`reply_preferences`
- `shared_experiences`（共同经历列表，附记忆 ID 溯源）
- `shared_expressions`（双方形成的特殊表达习惯）
- `history_summary`、`model_history`（历史服务过的模型与参数记录）
- `version`、`change_note`（人格配置演变记录）
- `consciousness_disclaimer`（明确区分模拟人格与真实主观意识）
