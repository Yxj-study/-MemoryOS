# 参与贡献（CONTRIBUTING）

欢迎任何希望打造「长期可迁移、隐私可控个人 AI 记忆系统」的开发者参与贡献！

## 不可妥协的工程红线

提交任何 PR 或功能前，请务必确认：

1. **开放主账本优先**：桌面端一切核心写入必须先落盘 `ledger/*.jsonl`，SQLite / FAISS 均为派生可重建层；移动端需保留 Local-First 同步信封字段与开放 JSON 导出能力。
2. **零静默云端降级**：任何 `private`（未显式授权）或 `highly_sensitive` 数据严禁自动发送至云端 API。
3. **「往日的我」时间防火墙**：历史检索必须同时满足 `event_time <= cutoff_time` 且 `known_at <= cutoff_time`，严禁未来信息泄漏。
4. **不覆盖历史事实**：冲突与并发编辑必须保留历史版本链或冲突分支。
5. **严禁提交任何个人数据或密钥**：提交前必须运行：
   ```bash
   python scripts/release_privacy_audit.py --root .
   python -m pytest tests -v
   ```
