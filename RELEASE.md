# 发布与升级规范（RELEASE）

## 1. 版本号与发布前强制隐私审计

拾忆遵循语义化版本（SemVer）。**严禁直接压缩开发目录发布！**

每次公开构建必须按以下流程执行：

1. 运行白名单隐私与密钥扫描（发现任何个人称呼、API Key、`.env`、`.sqlite`、`.jsonl` 或日志立即中止）：
   ```bash
   python scripts/release_privacy_audit.py --root .
   ```
2. 运行全量单元测试、安全隔离测试与 Playwright 桌面/移动端/无服务器离线测试：
   ```bash
   python -m pytest tests -v --basetemp=.pytest_tmp
   ```
3. 构建干净前端产物并打包 Windows 安装包与便携版，同时生成 `SHA256SUMS.txt`：
   ```bash
   cd frontend && npm run build
   cd .. && python desktop/build_desktop.py
   ```
4. 对最终发布目录再执行一次完整扫描：
   ```bash
   python scripts/release_privacy_audit.py --scan-dir dist/release_v0.1.0_beta
   ```

## 2. 用户升级安全原则

- 升级仅由用户主动确认触发，**不静默后台执行远程代码**；
- 升级前自动保留 `%LOCALAPPDATA%\MemoryOS\data` 并支持数据库版本自动迁移（`v001 -> v002 -> v003`）；
- 升级绝不静默修改用户的隐私策略（如 `allow_private_to_cloud` 或 `run_mode`）；
- 无商业代码签名证书时，必须在发布说明中如实注明签名状态并提供 `SHA256SUMS.txt` 校验值。
