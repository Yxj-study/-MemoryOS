# MemoryOS（拾忆）已知问题、客观边界与待验证清单

> 本清单如实记录第二阶段验收后尚未覆盖或存在客观边界的项目，绝不隐瞒或夸大验证范围。

---

## 一、明确标记为「待验证」的项目

1. **智谱 GLM 真实云端 API 对话调用**
   - **当前状态**：前端供应商配置界面、Windows 凭据管理器（`keyring`）安全存取 API Key、防密钥明文落盘与打包剥离均已通过自动化测试；但本机未配置 `ZHIPU_API_KEY`，尚未发起真实智谱云端推理请求。
   - **验证方式**：用户在「模型设置 → 智谱 GLM」中填入个人 API Key 后点击「测试连接」，再于「开始对话」中选择公开级别对话即可实测。
2. **完全未安装 Python / Node.js 的纯净第三方 Windows 电脑实机验证**
   - **当前状态**：`MemoryOS.exe` 与 `MemoryOS_Shiyi_Setup_0.2.0.exe` 均已在本机通过独立打包与脱壳自检（`--smoke-test`），验证其内嵌了 Python 3.12 运行时与已编译的前端静态资源；但受限于单机环境，尚未在另一台零开发环境的纯净 Windows 虚拟机上做实机安装测试。
   - **建议**：发布前在 Windows Sandbox 或纯净 Win11 虚拟机中双击安装 `MemoryOS_Shiyi_Setup_0.2.0.exe` 做一次最终发版复核。

---

## 二、已知问题与工程边界

1. **本地 CPU 版 PyTorch 加载 `BAAI/bge-m3` 的耗时与内存占用**
   - 本机默认 Anaconda 环境为 `torch 2.7.1+cpu`（未装 CUDA 版 PyTorch），导致 `BAAI/bge-m3` 落在 CPU 上运行，内存增量约 `1,695 MB`，首次下载与加载耗时 `282.21 s`（缓存后二次加载约数秒）。
   - **缓解与演进建议**：
     - 独立精简桌面安装包 `MemoryOS.exe` 为控制安装包体积，默认排除了庞大的 `torch` / `transformers` 运行时，内置毫秒级 `local-hash` 轻量向量，并新增支持直接调用本机 **Ollama GPU 向量接口**（如 `ollama pull bge-m3` 或 `mxbai-embed-large`），可在 RTX 4070 上直接走 GPU 加速且无需打包 2GB+ PyTorch。
     - 如在完整开发环境中希望直接以 PyTorch GPU 运行 `BAAI/bge-m3`，建议安装 CUDA 12.x 对应版本的 `torch`。
2. **ChatGPT 大体量导入时的单条逐次 FAISS 写入**
   - 日常几十至数百条会话导入流畅；若单次导入数万条历史消息并启用全量提取，建议导入完成后在「数据管理」点击一次「重建向量索引」以批量向量化，速度远快于逐条写入。
3. **PDF 扫描件与多模态图片/语音解析**
   - 当前支持可复制文本型 PDF（需 `pypdf`）、Word（`.docx`）、Markdown、TXT、JSON/JSONL；扫描版图片 PDF OCR 及语音/图片多模态记忆提取规划在后续阶段接入。
4. **前端单文件 Chunk 体积偏大**
   - Vite 构建时因包含 `katex` 与 `highlight.js` 语法库，主 JS bundle 约 `1.28 MB`（gzip 后 `391 KB`），本地回环加载在 100ms 内完成，但第三阶段可做按页面懒加载（`React.lazy`）进一步优化首屏体积。
5. **uvicorn / websockets 弃用警告**
   - 运行 Playwright 端到端测试时，上游 `uvicorn 0.34.0` 与 `websockets 14+` 之间存在 2 条第三方库 `DeprecationWarning`，不影响功能运行。
