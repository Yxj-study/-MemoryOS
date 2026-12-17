import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  CheckCircle2,
  Database,
  Download,
  FileUp,
  HardDrive,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatBytes, formatDate } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select, Switch } from "@/components/ui/primitives";
import { ConfirmDialog } from "@/components/ConfirmDialog";

interface StorageInfo {
  data_dir: string;
  total_bytes: number;
  breakdown: Record<string, { bytes: number; files: number }>;
}

interface ChatGPTPreviewResp {
  upload_token: string;
  filename: string;
  total_conversations: number;
  new_conversations: number;
  duplicate_conversations: number;
  total_messages: number;
  injection_warnings: number;
  conversations: Array<{
    index: number;
    external_id: string;
    title: string;
    created_at: string;
    message_count: number;
    branch_count: number;
    attachment_count: number;
    is_duplicate: boolean;
    injection_flagged: boolean;
  }>;
}

interface JobProgress {
  job_id: string;
  status: string;
  total: number;
  processed: number;
  progress_pct: number;
  succeeded: number;
  duplicates: number;
  failed: number;
  messages_imported: number;
  memories_extracted: number;
  relations_extracted: number;
  injection_warnings: number;
  errors: string[];
}

export function DataPage() {
  const { showToast } = useAppStore();
  const qc = useQueryClient();

  // 7-Step ChatGPT Wizard state
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizStep, setWizStep] = useState(1);
  const [preview, setPreview] = useState<ChatGPTPreviewResp | null>(null);
  const [selectedIdx, setSelectedIdx] = useState<number[]>([]);
  const [importPrivacy, setImportPrivacy] = useState("private");
  const [extractMems, setExtractMems] = useState(true);
  const [job, setJob] = useState<JobProgress | null>(null);
  const [uploading, setUploading] = useState(false);

  // Backup / Restore / Maintenance
  const [exportPassphrase, setExportPassphrase] = useState("");
  const [restorePassphrase, setRestorePassphrase] = useState("");
  const [restoreFile, setRestoreFile] = useState<File | null>(null);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [confirmCompact, setConfirmCompact] = useState(false);
  const [opOutput, setOpOutput] = useState<string>("");
  const [busyOp, setBusyOp] = useState(false);

  const docInputRef = useRef<HTMLInputElement | null>(null);
  const cgptInputRef = useRef<HTMLInputElement | null>(null);
  const restoreInputRef = useRef<HTMLInputElement | null>(null);

  const { data: storage, refetch: refetchStorage } = useQuery({
    queryKey: ["storage-info"],
    queryFn: () => apiFetch<StorageInfo>("/api/v1/migration/storage-info"),
  });

  // Poll running import job
  useEffect(() => {
    if (!job || !["running", "queued"].includes(job.status)) return;
    const timer = setInterval(async () => {
      try {
        const latest = await apiFetch<JobProgress>(`/api/v1/jobs/${job.job_id}`);
        setJob(latest);
        if (["completed", "cancelled", "failed"].includes(latest.status)) {
          setWizStep(7);
          qc.invalidateQueries({ queryKey: ["conversations"] });
          qc.invalidateQueries({ queryKey: ["memories"] });
          qc.invalidateQueries({ queryKey: ["home-summary"] });
          refetchStorage();
        }
      } catch {
        clearInterval(timer);
      }
    }, 500);
    return () => clearInterval(timer);
  }, [job, qc, refetchStorage]);

  const handleChatGPTFile = async (file: File) => {
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("privacy_level", importPrivacy);
      const pv = await apiFetch<ChatGPTPreviewResp>("/api/v1/import/chatgpt/upload-preview", {
        method: "POST",
        body: fd,
      });
      setPreview(pv);
      setSelectedIdx(pv.conversations.filter((c) => !c.is_duplicate).map((c) => c.index));
      setWizStep(3);
      showToast(`已安全解析 ${pv.total_conversations} 段对话`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setUploading(false);
    }
  };

  const startWizardJob = async () => {
    if (!preview) return;
    try {
      const started = await apiFetch<JobProgress>("/api/v1/import/chatgpt/start", {
        method: "POST",
        body: JSON.stringify({
          upload_token: preview.upload_token,
          selected_indices: selectedIdx,
          privacy_level: importPrivacy,
          extract_memories: extractMems,
        }),
      });
      setJob(started);
      setWizStep(6);
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const controlJob = async (act: "pause" | "resume" | "cancel") => {
    if (!job) return;
    const updated = await apiFetch<JobProgress>(`/api/v1/jobs/${job.job_id}/${act}`, { method: "POST" });
    setJob(updated);
  };

  const handleDocUpload = async (file: File) => {
    setBusyOp(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("privacy_level", "private");
      fd.append("extract_memories", "true");
      const rep = await apiFetch<Record<string, unknown>>("/api/v1/import/document/upload", {
        method: "POST",
        body: fd,
      });
      setOpOutput(JSON.stringify(rep, null, 2));
      await qc.invalidateQueries({ queryKey: ["memories"] });
      await refetchStorage();
      showToast(`文档《${file.name}》导入完成`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusyOp(false);
    }
  };

  const handleExportDownload = async () => {
    setBusyOp(true);
    try {
      const resp = await fetch("/api/v1/migration/export-download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passphrase: exportPassphrase.trim() || null }),
      });
      if (!resp.ok) throw new Error("导出失败");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = exportPassphrase.trim() ? "memoryos_digital_pack.mosenc" : "memoryos_digital_pack.zip";
      a.click();
      URL.revokeObjectURL(url);
      await refetchStorage();
      showToast("完整数字记忆包已生成并开始下载（不含明文密钥）", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusyOp(false);
    }
  };

  const handleRestoreConfirm = async () => {
    if (!restoreFile) return;
    setBusyOp(true);
    try {
      const fd = new FormData();
      fd.append("file", restoreFile);
      if (restorePassphrase.trim()) fd.append("passphrase", restorePassphrase.trim());
      const res = await apiFetch<Record<string, unknown>>("/api/v1/migration/restore-upload", {
        method: "POST",
        body: fd,
      });
      setOpOutput(JSON.stringify(res, null, 2));
      setConfirmRestore(false);
      setRestoreFile(null);
      await qc.invalidateQueries();
      showToast("备份校验通过并已完成恢复与索引重建", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusyOp(false);
    }
  };

  const runMaintenance = async (endpoint: string, label: string) => {
    setBusyOp(true);
    try {
      const res = await apiFetch<Record<string, unknown>>(endpoint, { method: "POST" });
      setOpOutput(JSON.stringify(res, null, 2));
      await refetchStorage();
      showToast(`${label}已完成`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusyOp(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-6">
      <div>
        <h1 className="text-2xl font-serif font-semibold text-ink">数据管理与跨设备迁移</h1>
        <p className="text-xs text-ink-muted mt-1">
          全部命令行维护操作已图形化。你的原始记录采用开放 JSONL 格式，随时可一键打包带走并在新电脑无损恢复。
        </p>
      </div>

      {/* Storage Space Overview */}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <HardDrive className="w-4 h-4 text-accent" />
            <span>本地存储空间</span>
          </div>
          <span className="text-xs text-ink-subtle font-mono">{storage?.data_dir || "-"}</span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {[
            ["开放主账本", storage?.breakdown.ledger],
            ["SQLite 数据库", storage?.breakdown.database],
            ["FAISS 向量索引", storage?.breakdown.indexes],
            ["媒体与附件", storage?.breakdown.media],
            ["本地备份包", storage?.breakdown.backups],
          ].map(([label, info]) => {
            const st = info as { bytes: number; files: number } | undefined;
            return (
              <div key={String(label)} className="p-3 rounded-xl bg-surface/70 border border-border/70">
                <div className="text-[11px] text-ink-muted">{String(label)}</div>
                <div className="text-base font-semibold text-ink mt-1">{formatBytes(st?.bytes || 0)}</div>
                <div className="text-[10px] text-ink-subtle">{st?.files || 0} 个文件</div>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Primary Action Cards: Import & Export/Restore */}
      <div className="grid md:grid-cols-2 gap-5">
        {/* Import Card */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <FileUp className="w-4 h-4 text-accent" />
            <h2 className="text-base font-semibold text-ink">导入历史记录</h2>
          </div>
          <p className="text-xs text-ink-muted leading-relaxed">
            完整还原 ChatGPT 对话分支、时间戳与附件，或拖拽导入 Markdown、TXT、JSON、Word、PDF 文档。所有导入内容自动进行注入安全隔离。
          </p>
          <div className="flex flex-wrap gap-2.5">
            <Button
              variant="primary"
              onClick={() => {
                setWizardOpen(true);
                setWizStep(1);
                setPreview(null);
                setJob(null);
              }}
              data-testid="open-chatgpt-wizard"
            >
              <Sparkles className="w-4 h-4" />
              ChatGPT 历史导入向导
            </Button>
            <Button variant="secondary" onClick={() => docInputRef.current?.click()} disabled={busyOp}>
              <Upload className="w-4 h-4" />
              导入笔记 / 文档
            </Button>
            <input
              ref={docInputRef}
              type="file"
              className="hidden"
              accept=".md,.txt,.json,.jsonl,.docx,.pdf"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleDocUpload(f);
                e.target.value = "";
              }}
            />
          </div>
        </Card>

        {/* Export / Backup Card */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Archive className="w-4 h-4 text-warm" />
            <h2 className="text-base font-semibold text-ink">导出数字记忆包 / 备份</h2>
          </div>
          <p className="text-xs text-ink-muted leading-relaxed">
            一键打包原始对话、记忆、人物关系、AI 身份档案、时代快照、校验清单与恢复说明书（绝不包含明文 API 密钥）。
          </p>
          <div className="flex gap-2">
            <Input
              type="password"
              value={exportPassphrase}
              onChange={(e) => setExportPassphrase(e.target.value)}
              placeholder="可选：填写加密口令（留空导出明文 ZIP）"
            />
            <Button variant="warm" onClick={handleExportDownload} disabled={busyOp} data-testid="export-pack-btn" className="shrink-0">
              <Download className="w-4 h-4" />
              一键导出
            </Button>
          </div>
        </Card>
      </div>

      {/* 7-Step ChatGPT Import Wizard */}
      {wizardOpen && (
        <Card className="p-6 border-accent/40 shadow-soft space-y-5" data-testid="chatgpt-wizard">
          <div className="flex items-center justify-between">
            <div>
              <Badge tone="accent">ChatGPT 历史导入向导 · 第 {wizStep} / 7 步</Badge>
              <h3 className="text-base font-semibold text-ink mt-1.5">
                {
                  [
                    "",
                    "第一步：如何获得 ChatGPT 官方导出文件",
                    "第二步：选择 ZIP 或 conversations.json",
                    "第三步：解析完成与导入预览",
                    "第四步：勾选需要导入的会话",
                    "第五步：配置隐私与记忆提取策略",
                    "第六步：实时导入进度",
                    "第七步：导入结果汇总",
                  ][wizStep]
                }
              </h3>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setWizardOpen(false)}>
              关闭向导
            </Button>
          </div>

          {wizStep === 1 && (
            <div className="space-y-3 text-xs text-ink-muted leading-relaxed">
              <p>1. 打开 ChatGPT 网页端，点击左下角头像 → 设置（Settings）→ 数据控制（Data Controls）。</p>
              <p>2. 点击「导出数据（Export data）」，确认后 ChatGPT 会将下载链接发送至你的邮箱。</p>
              <p>3. 下载得到的 ZIP 压缩包无需手动解压，下一步可直接拖入拾忆（自动执行防路径越界与防炸弹安全解压）。</p>
              <Button variant="primary" size="sm" onClick={() => setWizStep(2)} data-testid="wizard-step1-next">
                我已准备好文件，下一步
              </Button>
            </div>
          )}

          {wizStep === 2 && (
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const f = e.dataTransfer.files?.[0];
                if (f) handleChatGPTFile(f);
              }}
              className="border-2 border-dashed border-border rounded-2xl p-8 text-center space-y-3 bg-canvas"
            >
              <FileUp className="w-8 h-8 text-accent mx-auto" />
              <div className="text-sm font-medium text-ink">拖拽 ChatGPT 导出的 .zip 或 conversations.json 到此处</div>
              <p className="text-xs text-ink-subtle">本地解析，不上传任何外部服务器</p>
              <Button variant="primary" size="sm" onClick={() => cgptInputRef.current?.click()} disabled={uploading}>
                {uploading ? "正在安全解析..." : "选择文件"}
              </Button>
              <input
                ref={cgptInputRef}
                type="file"
                className="hidden"
                data-testid="chatgpt-file-input"
                accept=".zip,.json"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleChatGPTFile(f);
                  e.target.value = "";
                }}
              />
            </div>
          )}

          {wizStep === 3 && preview && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">总会话数</div>
                  <div className="text-lg font-semibold text-ink">{preview.total_conversations}</div>
                </div>
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">新增会话</div>
                  <div className="text-lg font-semibold text-accent">{preview.new_conversations}</div>
                </div>
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">已存在跳过</div>
                  <div className="text-lg font-semibold text-ink-muted">{preview.duplicate_conversations}</div>
                </div>
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">总消息条数</div>
                  <div className="text-lg font-semibold text-ink">{preview.total_messages}</div>
                </div>
              </div>
              {preview.injection_warnings > 0 && (
                <div className="text-xs text-warm bg-warm-soft px-3 py-2 rounded-xl">
                  检测到 {preview.injection_warnings} 处疑似提示词指令文本，系统已自动标记为纯数据存档隔离，绝不执行。
                </div>
              )}
              <div className="flex justify-end gap-2">
                <Button variant="secondary" size="sm" onClick={() => setWizStep(2)}>重新选文件</Button>
                <Button variant="primary" size="sm" onClick={() => setWizStep(4)} data-testid="wizard-step3-next">
                  下一步：挑选会话
                </Button>
              </div>
            </div>
          )}

          {wizStep === 4 && preview && (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-ink-muted">已选择 {selectedIdx.length} / {preview.conversations.length} 段会话</span>
                <div className="flex gap-2">
                  <button
                    className="text-accent hover:underline"
                    onClick={() => setSelectedIdx(preview.conversations.map((c) => c.index))}
                  >
                    全选
                  </button>
                  <button
                    className="text-ink-muted hover:underline"
                    onClick={() => setSelectedIdx(preview.conversations.filter((c) => !c.is_duplicate).map((c) => c.index))}
                  >
                    仅选新增
                  </button>
                </div>
              </div>
              <div className="max-h-56 overflow-y-auto border border-border rounded-xl divide-y divide-border">
                {preview.conversations.map((c) => {
                  const checked = selectedIdx.includes(c.index);
                  return (
                    <label key={c.index} className="flex items-center gap-3 px-3 py-2.5 text-xs hover:bg-surface/60 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedIdx((prev) =>
                            checked ? prev.filter((x) => x !== c.index) : [...prev, c.index]
                          )
                        }
                      />
                      <div className="flex-1 min-w-0">
                        <div className="font-medium text-ink truncate">{c.title}</div>
                        <div className="text-[10px] text-ink-subtle">
                          {formatDate(c.created_at)} · {c.message_count} 条消息 · {c.branch_count} 个分支
                        </div>
                      </div>
                      {c.is_duplicate && <Badge>已存在</Badge>}
                      {c.injection_flagged && <Badge tone="warm">已隔离指令</Badge>}
                    </label>
                  );
                })}
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" size="sm" onClick={() => setWizStep(3)}>上一步</Button>
                <Button variant="primary" size="sm" onClick={() => setWizStep(5)} disabled={selectedIdx.length === 0} data-testid="wizard-step4-next">
                  下一步：提取策略
                </Button>
              </div>
            </div>
          )}

          {wizStep === 5 && (
            <div className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted">导入数据默认隐私级别</label>
                  <Select value={importPrivacy} onChange={(e) => setImportPrivacy(e.target.value)} className="w-full">
                    <option value="private">私人（默认仅本地）</option>
                    <option value="highly_sensitive">高度敏感（严禁出网）</option>
                    <option value="public">公开</option>
                  </Select>
                </div>
                <div className="flex items-end pb-1">
                  <Switch checked={extractMems} onChange={setExtractMems} label="自动提取结构化长期记忆与人物关系" />
                </div>
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" size="sm" onClick={() => setWizStep(4)}>上一步</Button>
                <Button variant="primary" size="sm" onClick={startWizardJob} data-testid="wizard-start-import">
                  开始导入 ({selectedIdx.length} 段会话)
                </Button>
              </div>
            </div>
          )}

          {wizStep === 6 && job && (
            <div className="space-y-4">
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs text-ink-muted">
                  <span>状态：{job.status}</span>
                  <span>{job.processed} / {job.total} ({job.progress_pct}%)</span>
                </div>
                <div className="h-2 w-full bg-surface rounded-full overflow-hidden">
                  <div className="h-full bg-accent transition-all duration-200" style={{ width: `${job.progress_pct}%` }} />
                </div>
              </div>
              <div className="flex gap-2">
                {job.status === "running" && (
                  <Button variant="secondary" size="sm" onClick={() => controlJob("pause")}>
                    <Pause className="w-3.5 h-3.5" /> 暂停
                  </Button>
                )}
                {job.status === "paused" && (
                  <Button variant="primary" size="sm" onClick={() => controlJob("resume")}>
                    <Play className="w-3.5 h-3.5" /> 继续导入
                  </Button>
                )}
                <Button variant="danger" size="sm" onClick={() => controlJob("cancel")}>
                  <XCircle className="w-3.5 h-3.5" /> 取消
                </Button>
              </div>
            </div>
          )}

          {wizStep === 7 && job && (
            <div className="space-y-4" data-testid="wizard-summary">
              <div className="flex items-center gap-2 text-accent text-sm font-medium">
                <CheckCircle2 className="w-4 h-4" />
                <span>导入任务已结束（状态：{job.status}）</span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">成功导入会话</div>
                  <div className="text-lg font-semibold text-accent">{job.succeeded}</div>
                </div>
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">重复跳过</div>
                  <div className="text-lg font-semibold text-ink-muted">{job.duplicates}</div>
                </div>
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">提取长期记忆</div>
                  <div className="text-lg font-semibold text-ink">{job.memories_extracted}</div>
                </div>
                <div className="p-3 rounded-xl bg-surface">
                  <div className="text-[11px] text-ink-muted">失败数</div>
                  <div className="text-lg font-semibold text-danger">{job.failed}</div>
                </div>
              </div>
              <div className="flex justify-end gap-2">
                {job.status === "failed" && (
                  <Button variant="secondary" size="sm" onClick={() => controlJob("resume")}>
                    失败重试
                  </Button>
                )}
                <Button variant="primary" size="sm" onClick={() => setWizardOpen(false)}>
                  完成
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}

      {/* Restore & Maintenance Operations */}
      <div className="grid md:grid-cols-2 gap-5">
        <Card className="p-5 space-y-3.5">
          <div className="flex items-center gap-2">
            <RotateCcw className="w-4 h-4 text-accent" />
            <h2 className="text-base font-semibold text-ink">恢复备份 / 跨设备迁移</h2>
          </div>
          <p className="text-xs text-ink-muted leading-relaxed">
            上传此前导出的 `.zip` 或 `.mosenc` 记忆包。系统会先在隔离临时目录完成 SHA-256 校验，若文件损坏自动中止且不影响原数据。
          </p>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => restoreInputRef.current?.click()}>
              <Upload className="w-3.5 h-3.5" />
              {restoreFile ? restoreFile.name : "选择备份包"}
            </Button>
            <input
              ref={restoreInputRef}
              type="file"
              className="hidden"
              accept=".zip,.mosenc"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) setRestoreFile(f);
                e.target.value = "";
              }}
            />
            <Input
              type="password"
              value={restorePassphrase}
              onChange={(e) => setRestorePassphrase(e.target.value)}
              placeholder="若已加密，输入解密口令"
              className="flex-1 min-w-[160px]"
            />
            <Button
              variant="danger"
              size="sm"
              disabled={!restoreFile || busyOp}
              onClick={() => setConfirmRestore(true)}
            >
              校验并恢复
            </Button>
          </div>
        </Card>

        <Card className="p-5 space-y-3.5">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-accent" />
            <h2 className="text-base font-semibold text-ink">账本校验与索引维护</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" disabled={busyOp} onClick={() => runMaintenance("/api/v1/migration/verify", "完整性校验")} data-testid="verify-btn">
              <ShieldCheck className="w-3.5 h-3.5 text-accent" />
              数据完整性检查
            </Button>
            <Button variant="secondary" size="sm" disabled={busyOp} onClick={() => runMaintenance("/api/v1/migration/rebuild-index", "向量索引重建")} data-testid="rebuild-index-btn">
              <RefreshCw className="w-3.5 h-3.5" />
              重建向量索引
            </Button>
            <Button variant="secondary" size="sm" disabled={busyOp} onClick={() => runMaintenance("/api/v1/migration/migrate", "数据库结构迁移")}>
              <Database className="w-3.5 h-3.5" />
              检查数据库升级
            </Button>
            <Button variant="danger" size="sm" disabled={busyOp} onClick={() => setConfirmCompact(true)}>
              <Trash2 className="w-3.5 h-3.5" />
              清理已删除冗余数据
            </Button>
          </div>
        </Card>
      </div>

      {opOutput && (
        <Card className="p-4">
          <div className="text-xs font-medium text-ink-muted mb-2">最近一次维护操作结果</div>
          <pre className="text-xs text-ink-muted bg-surface p-3 rounded-xl overflow-x-auto">{opOutput}</pre>
        </Card>
      )}

      <ConfirmDialog
        open={confirmRestore}
        title="确认从备份包恢复当前数据目录？"
        description="系统会先验证 SHA-256 完整性并自动备份现有目录，若恢复失败将自动回滚。确认继续？"
        confirmLabel="确认校验并恢复"
        loading={busyOp}
        onCancel={() => setConfirmRestore(false)}
        onConfirm={handleRestoreConfirm}
      />

      <ConfirmDialog
        open={confirmCompact}
        title="物理压缩账本并清理已删除记录？"
        description="该操作会从 JSONL 主账本中物理移除此前标记为永久删除（Tombstone）的条目并刷新校验清单，清理后不可恢复。"
        confirmLabel="确认清理"
        loading={busyOp}
        onCancel={() => setConfirmCompact(false)}
        onConfirm={async () => {
          setConfirmCompact(false);
          await runMaintenance("/api/v1/migration/compact", "账本冗余清理");
        }}
      />
    </div>
  );
}
