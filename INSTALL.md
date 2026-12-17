# 安装与快速上手指南（INSTALL）

## 1. Windows 桌面端（普通用户推荐，无需 Python / Node.js / Docker）

### 方式 A：标准安装程序（推荐）
1. 下载 `MemoryOS-Setup-0.1.0.exe` 并核对 `SHA256SUMS.txt` 校验值。
2. 双击运行中文安装向导，选择安装目录（支持中文路径与空格路径），勾选「创建桌面快捷方式」。
   > **签名说明**：当前公开测试版（v0.1.0 Beta）暂未购买商业代码签名证书，Windows SmartScreen 首次运行可能出现「未知发布者」提示，属开源无签名程序正常现象，请务必核对 `SHA256SUMS.txt` 后再选择「仍要运行」。
3. 安装完成后双击桌面「拾忆」图标即可打开，按 8 步引导设置你的称呼、AI 伙伴名称与模型即可使用。
4. **数据安全**：你的记忆独立保存在 `%LOCALAPPDATA%\MemoryOS\data\`，软件升级不会覆盖个人数据，卸载时默认保留个人记忆。

### 方式 B：免安装便携版
1. 下载 `MemoryOS-Portable-0.1.0.zip` 并解压至任意目录（例如 U 盘或 D 盘）。
2. 双击目录中的 `MemoryOS.exe` 即可运行。
3. 便携版数据默认保存在 `%LOCALAPPDATA%\MemoryOS\data\`（若需将记忆随便携目录一起存放，可在启动前设置环境变量 `MEMORYOS_DATA_DIR` 指向同目录的 `data` 文件夹，并定期在「数据管理」中加密备份）。

## 2. 手机浏览器 / PWA 体验版（独立本地运行，无需电脑开机）

1. 将构建后的前端静态站点（`frontend/dist`）部署至任意静态托管或局域网页面后，用手机 Chrome / Edge / Safari 打开。
2. 点击浏览器菜单中的「添加到主屏幕 / 安装应用」即可作为独立 PWA 使用。
3. 手机端采用 **Local-First 无服务器架构**：所有记忆保存在本机 IndexedDB，离线可浏览、记录、搜索与进入「往日的我」；也可直接配置自己的云端模型 API Key，或在连接同一局域网时与电脑端按需双向同步。

## 3. Android / iOS 原生工程

详见 [docs/MOBILE_BUILD_GUIDE.md](docs/MOBILE_BUILD_GUIDE.md)。

## 4. 开发者源码运行（可选）

```bash
# 后端（Python 3.12+）
pip install -e .
python -m uvicorn memoryos.api.app:create_app --factory --host 127.0.0.1 --port 8000

# 前端（Node 20+）
cd frontend
npm install
npm run dev
```
