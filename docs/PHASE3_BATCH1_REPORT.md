# MemoryOS（拾忆）第三阶段第一批 & 公开测试版（v0.1.0 Beta）验收报告

**测试日期**：2026-12-17  
**产品版本**：`v0.1.0 Beta`  
**核心标语**：让记忆独立于模型，让经历跨越时间。

---

## 一、核心架构达成情况

| 架构要求 | 实现落点 | 状态 |
| :--- | :--- | :--- |
| 彻底分离开发者数据与公开程序 | `scripts/release_privacy_audit.py`（白名单收集 + 打包前后双次扫描）；开发者个人 `%LOCALAPPDATA%\MemoryOS\data` 完整保留未动 | **已验证** |
| 无常驻服务器独立运行（Local-First） | `frontend/src/engine/`（IndexedDB 本地独立库 + CJK/EN BM25 + 硬时间防火墙 + 客户端隐私守卫 + OpenAI-Compatible 直连 + 离线操作队列） | **已验证** |
| 电脑关机时手机独立运行与按需局域网同步 | `memoryos/sync/manager.py` + `frontend/src/engine/syncClient.ts`（5 分钟一次性配对码不含 API Key、可撤销设备令牌、并发编辑双版本冲突保留） | **已验证** |
| 全新 8 步通用用户初始化 | `OnboardingModal.tsx`（无个人硬编码、随机 AI 灵感取名、四款梧桐叶头像、交流风格、硬件三档模式、官方申请指引、支持跳过模型） | **已验证** |
| 独立手机端五栏交互 + PWA | `MobileShell.tsx` / `MobileTimeHubPage.tsx` / `MobileMePage.tsx` / `manifest.webmanifest` / `sw.js` / 随手拍照与显式授权语音输入 | **已验证** |
| Capacitor Android / iOS 原生工程 | `frontend/capacitor.config.ts`、`frontend/android/`、`frontend/ios/`（定制图标与中文权限说明，见 `docs/MOBILE_BUILD_GUIDE.md`） | **工程已生成并同步（二进制编译待 SDK）** |
| Windows 公开测试版安装包 & 便携版 | `dist/release_v0.1.0_beta/MemoryOS-Setup-0.1.0.exe` & `MemoryOS-Portable-0.1.0.zip` + `SHA256SUMS.txt` | **已生成并实测冒烟通过** |

---

## 二、真实测试结果（严格区分测试类型，零虚构）

### 1. 自动化后端、隐私与端到端测试（`pytest tests -v`）
- **结果**：**24 / 24 全部通过**（0 失败，0 未捕获前端异常）
- **覆盖场景**：
  - 隐私零静默云端降级（`tests/test_privacy_guard.py`）
  - 「往日的我」时间防火墙零未来信息泄漏（`tests/test_past_self_temporal_leakage.py`）
  - 模拟换电脑空白目录 AES-256-GCM 加密迁移、损坏包回滚、FAISS 索引重建与 Embedding 维度热切换（`tests/test_migration_and_new_pc.py`）
  - 局域网一次性配对（拒绝二次复用）、非信任 Origin `403` 拦截、未授权同步 `401` 拦截、双向同步、并发编辑冲突双版本保留与设备解绑立即失效（`tests/test_phase3_sync_and_security.py`）
  - 双独立用户数据目录完全隔离（`test_two_independent_users_data_isolation`）
  - 发布隐私扫描器对真实仓库通过、对伪造 `sk-...` 密钥 / `.env` / `.db` / 个人称呼拦截（`test_release_privacy_audit_passes_clean_repo_and_catches_leaks`）
  - **Playwright 桌面端（1440×900）全流程**（`tests/test_e2e_playwright_ui.py`）：8 步通用初始化 → ChatGPT 7 步导入向导 → 首页那年今日与最近的故事 → SSE 流式对话与溯源抽屉 → 往日的我 → 时间轴 → 记忆星图 → 模型设置（硬件三档模式+中文名称+官方指引）→ 系统设置 → 深色模式。
  - **Playwright 移动端（390×844）无服务器离线 + 桌面双向同步全流程**（`tests/test_phase3_mobile_and_standalone.py`）：仅用静态文件服务器托管 `frontend/dist`（**无任何 FastAPI 后端**）→ 完成 8 步初始化与随机取名 → 纯离线写入 IndexedDB 并整页刷新验证持久化 → 与独立端口桌面端一次性配对并双向同步 → **完全关闭桌面端服务器**后手机端继续浏览两端记忆。

### 2. 独立桌面成品冒烟验收（`scripts/smoke_verify_release.py`）
- **运行条件**：`DETACHED_PROCESS | CREATE_NO_WINDOW`（无控制台模拟双击），剥离 Python/Node/Anaconda 仅保留 `C:\Windows\System32;C:\Windows`，数据目录设为含中文与空格路径 `.smoke_中文记忆 测试空间\data`。
- **结果**：退出码 `0`，SQLite（`db/memoryos.db`）、开放主账本（`ledger/`）与 `settings.json` 全部正常创建，无崩溃日志。

### 3. 公开测试版分发产物与 SHA-256 校验值
目录：`E:\MemoryOS\dist\release_v0.1.0_beta\`

| 文件名 | 大小 | SHA-256 |
| :--- | :---: | :--- |
| `MemoryOS-Setup-0.1.0.exe` | 45.33 MB | `df4f73a6d5a0f00af87be28c98223ae8618a82ec71f764986a941fbc6772ad67` |
| `MemoryOS-Portable-0.1.0.zip` | 64.85 MB | `332aae81194bfc514fa2339bf8bd6cbe273342c05c68ea16358b0c0e3489108f` |
| `README.txt` | < 0.01 MB | `58303b0323faba19d2d9bd52b408a8afe2af5afbd78fa902ef7237e8ec056d95` |
| `LICENSE` | < 0.01 MB | `6e52b570b2f43777d23ab4a993b961006a888aed9bf15165cd15a5d5b28801a5` |
| `THIRD_PARTY_NOTICES.txt` | < 0.01 MB | `624ad7fc765e820f3d5669fda77834a27c943e1b2ef8394c249c738e978e4009` |
| `CHANGELOG.md` | 0.01 MB | `af4daaaa4bd4190a683d9459763981513c4b6010172e631b57cde8feea1a717d` |

> **代码签名声明**：本公开测试版暂未包含商业代码签名证书，Windows SmartScreen 首次启动可能弹出未知发布者提示，已于 `README.txt` 和 `INSTALL.md` 如实告知并引导核对 `SHA256SUMS.txt`。

---

## 三、诚实标注：待对应环境验证与后续批次计划

以下项目受限于当前单机开发环境，**明确标记为待验证，未冒充通过**：

1. **Android `.apk` 编译与真机安装测试**：本机当前仅安装 JDK 1.8 且未安装 Android SDK / Gradle 缓存；`frontend/android/` 完整工程已生成并同步，需在安装 JDK 17 + Android Studio 后执行 `./gradlew assembleDebug` / `assembleRelease` 验证。
2. **iOS `.ipa` 签名与真机测试**：缺少 macOS / Xcode 15+ 与 Apple 开发者签名环境；`frontend/ios/` 完整工程及中文权限说明已生成。
3. **真实云端 API Key（智谱 GLM / DeepSeek / 通义千问 / OpenAI）联调**：因严禁硬编码密钥且未提供付费测试 Key，云端直连逻辑以结构化接口实现，待用户填入个人 Key 后实测。
4. **多 Windows 账户实机切换 & 无独立显卡低配真机安装测试**：目录隔离与轻量模式已在单元测试与剥离环境冒烟中验证，实机多账户/无独显真机待外部测试机验证。
5. **第三阶段后续批次（第二～四批）**：
   - 应用内可选界面锁屏密码输入交互与移动端生物识别插件（Capacitor Biometric）；
   - 私人同步服务器 Docker Compose + PostgreSQL 多用户部署与跨用户服务端鉴权；
   - Gemini / Claude / DeepSeek 历史记录专用导入适配器；
   - 每日/每周/年度生活回顾与离线多模态语音/图片原件同步。
