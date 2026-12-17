# MemoryOS（拾忆）分阶段演进路线图（ROADMAP）

## 第一阶段：可运行 MVP 与核心基石（当前阶段）
- [x] 项目脚手架、Git 仓库与 8 份核心设计文档
- [ ] 开放主账本（JSONL + Tombstone + Compaction + SHA-256 清单）
- [ ] SQLite 数据库 Schema 与版本迁移脚本（预留 PostgreSQL 适配）
- [ ] 隐私守卫（零静默云端降级）、AES-256-GCM 加密与提示词注入隔离
- [ ] 模型提供方抽象层：OpenAI Compatible（GLM/DeepSeek/Qwen）+ Ollama + 本地 BGE-M3（懒加载）+ 按需 Reranker
- [ ] 混合检索管线（时间/实体解析 + FAISS + BM25 + RRF + 重排 + 遗忘衰减与置顶加权）
- [ ] 自动记忆提取、去重、事实/推断分离与冲突版本链
- [ ] 独立 AI 身份档案管理与演变记录
- [ ] **「往日的我（Past Self）」**：硬性时间防火墙、年度快照、历史对话溯源、跨时空回信与时间泄漏测试集
- [ ] 完整 ChatGPT `conversations.json` 导入器（分支/时间/附件/标题/去重/预览/断点续传）及多格式文档导入
- [ ] 完整 CLI 迁移工具（`backup / restore / export / import / migrate / verify / rebuild-index`）
- [ ] RAG 与记忆质量量化评测模块（Recall@K / MRR / NDCG / 时间准确率 / 泄漏率 / P95 / 内存显存）
- [ ] FastAPI 后端 + 温暖深色预览 Web 界面 + 模拟换电脑端到端验证

## 第二阶段：记忆深度增强
- [ ] 多轮自动提取与冲突交互确认工作流增强
- [ ] 长期动态用户画像与成长轨迹自动归纳
- [ ] 语义聚类与跨年份主题演进分析
- [ ] 个人记忆基准测试集（Golden Dataset）可视化标注工具
- [ ] 定时 3-2-1 自动备份与周期性自动恢复演练任务

## 第三阶段：产品化数字生活空间
- [ ] React + TypeScript + Tailwind CSS 独立前端工程
- [ ] 完整 11 大功能页面：首页、AI 对话、我的记忆、人生时间轴、往日的我、共同记忆、人物关系、记忆星图（力导向可视化）、数据管理、模型设置、系统设置
- [ ] 可选 PostgreSQL 生产存储适配器与 Neo4j 人物/事件知识图谱引擎
- [ ] 图片 OCR / 多模态描述与语音转录离线导入

## 第四阶段：具身智能与实体机器人接入
- [ ] 接入 ASR（Whisper / FunASR）与 TTS 语音交互流水线
- [ ] 多模态视觉记忆与摄像头场景感知接入
- [ ] ROS2 话题/服务桥接与 ESP32 端侧硬件通信协议
- [ ] MCP 工具调用总线，为实体伴侣机器人提供统一长期记忆服务
