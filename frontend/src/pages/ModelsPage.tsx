import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Cloud,
  Cpu,
  KeyRound,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sliders,
  Trash2,
  Zap,
} from "lucide-react";
import { apiFetch, type ModelsResponse, type ProviderInfo } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select, Switch } from "@/components/ui/primitives";

const PRESETS: Record<string, { label: string; kind: string; base_url: string; model: string }> = {
  zhipu: { label: "智谱 GLM", kind: "openai_compatible", base_url: "https://open.bigmodel.cn/api/paas/v4", model: "glm-4-flash" },
  deepseek: { label: "DeepSeek", kind: "openai_compatible", base_url: "https://api.deepseek.com/v1", model: "deepseek-chat" },
  qwen: { label: "通义千问 Qwen", kind: "openai_compatible", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-plus" },
  openai_compat: { label: "OpenAI Compatible", kind: "openai_compatible", base_url: "https://api.openai.com/v1", model: "gpt-4o-mini" },
  ollama_local: { label: "Ollama 本地模型", kind: "ollama", base_url: "http://127.0.0.1:11434", model: "qwen2.5:7b" },
};

export function ModelsPage() {
  const { showToast } = useAppStore();
  const qc = useQueryClient();

  const [advancedMode, setAdvancedMode] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string>("zhipu");
  const [customName, setCustomName] = useState("");
  const [addingCustom, setAddingCustom] = useState(false);

  const [form, setForm] = useState({
    label: "",
    kind: "openai_compatible",
    base_url: "",
    model: "",
    api_key: "",
    temperature: 0.4,
    max_tokens: 2048,
    max_context_tokens: 32768,
    timeout_sec: 60,
  });
  const [remoteModels, setRemoteModels] = useState<string[]>([]);
  const [testState, setTestState] = useState<{ ok: boolean; message: string; latency_ms?: number } | null>(null);
  const [busy, setBusy] = useState(false);

  const [embBackend, setEmbBackend] = useState("local-hash");
  const [embModel, setEmbModel] = useState("BAAI/bge-m3");
  const [embDevice, setEmbDevice] = useState("auto");
  const [embDim, setEmbDim] = useState(256);

  const { data: models } = useQuery({
    queryKey: ["models"],
    queryFn: async () => {
      const res = await apiFetch<ModelsResponse>("/api/v1/models");
      setEmbBackend(res.embedding.backend);
      setEmbDevice(res.embedding.device);
      if (res.embedding.backend !== "local-hash") {
        setEmbModel(res.embedding.model_name);
      }
      return res;
    },
  });

  const providers = models?.registered_providers || {};
  const activeProv: ProviderInfo | undefined = providers[selectedKey];

  const loadProviderToForm = (key: string) => {
    setSelectedKey(key);
    setAddingCustom(false);
    setTestState(null);
    setRemoteModels([]);
    const p = providers[key];
    const preset = PRESETS[key];
    setForm({
      label: p?.label || preset?.label || key,
      kind: p?.kind || preset?.kind || "openai_compatible",
      base_url: p?.base_url || preset?.base_url || "",
      model: p?.model || preset?.model || "",
      api_key: "",
      temperature: p?.temperature ?? 0.4,
      max_tokens: p?.max_tokens ?? 2048,
      max_context_tokens: p?.max_context_tokens ?? 32768,
      timeout_sec: p?.timeout_sec ?? 60,
    });
  };

  const handleSaveProvider = async () => {
    const targetName = addingCustom ? customName.trim().toLowerCase().replace(/\s+/g, "_") : selectedKey;
    if (!targetName) {
      showToast("请先输入自定义供应商英文标识", "error");
      return;
    }
    setBusy(true);
    try {
      await apiFetch(`/api/v1/models/providers/${targetName}`, {
        method: "PUT",
        body: JSON.stringify({
          kind: form.kind,
          label: form.label || targetName,
          base_url: form.base_url,
          model: form.model,
          api_key: form.api_key || null,
          temperature: Number(form.temperature),
          max_tokens: Number(form.max_tokens),
          max_context_tokens: Number(form.max_context_tokens),
          timeout_sec: Number(form.timeout_sec),
        }),
      });
      setForm((f) => ({ ...f, api_key: "" }));
      setAddingCustom(false);
      setSelectedKey(targetName);
      await qc.invalidateQueries({ queryKey: ["models"] });
      showToast("模型配置已保存（密钥已安全写入系统凭据管理器）", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleTest = async () => {
    setBusy(true);
    setTestState(null);
    try {
      const res = await apiFetch<{ ok: boolean; message: string; latency_ms?: number }>(
        `/api/v1/models/providers/${selectedKey}/test`,
        { method: "POST" }
      );
      setTestState(res);
    } catch (e) {
      setTestState({ ok: false, message: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const handleFetchModels = async () => {
    setBusy(true);
    try {
      const res = await apiFetch<{ ok: boolean; models: string[]; error?: string }>(
        `/api/v1/models/providers/${selectedKey}/remote-models`
      );
      if (res.ok) {
        setRemoteModels(res.models);
        showToast(`获取到 ${res.models.length} 个可用模型`, "ok");
      } else {
        showToast(res.error || "未能获取模型列表", "error");
      }
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleSwitchDefault = async (name: string) => {
    try {
      await apiFetch("/api/v1/models/switch", {
        method: "POST",
        body: JSON.stringify({ provider_name: name, reason: "模型设置页面一键切换" }),
      });
      await qc.invalidateQueries({ queryKey: ["models"] });
      showToast(`已将默认模型切换至 ${name}`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleDeleteKey = async () => {
    await apiFetch(`/api/v1/models/providers/${selectedKey}/key`, { method: "DELETE" });
    await qc.invalidateQueries({ queryKey: ["models"] });
    showToast("已从系统凭据管理器移除该 API Key", "ok");
  };

  const handleEmbeddingAction = async (action: "apply" | "unload") => {
    setBusy(true);
    try {
      await apiFetch("/api/v1/models/embedding", {
        method: "PUT",
        body: JSON.stringify({
          backend: embBackend,
          model_name: embBackend === "local-hash" ? `local-hash-${embDim}` : embModel,
          device: embDevice,
          hash_dim: Number(embDim),
          action,
        }),
      });
      await qc.invalidateQueries({ queryKey: ["models"] });
      showToast(action === "unload" ? "已释放 Embedding 模型内存/显存" : "Embedding 配置已生效并完成原子索引重建", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const allKeys = Array.from(new Set([...Object.keys(PRESETS), ...Object.keys(providers)]));

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-serif font-semibold text-ink">模型设置</h1>
          <p className="text-xs text-ink-muted mt-1">
            无需编辑 .env 文件。所有 API Key 仅保存在本机操作系统凭据库中，绝不写入浏览器存储或明文日志。
          </p>
        </div>
        <Switch checked={advancedMode} onChange={setAdvancedMode} label="高级参数模式" />
      </div>

      {/* Security Banner */}
      <div className="flex items-center gap-2.5 px-4 py-3 rounded-2xl bg-accent-soft/70 border border-accent/20 text-xs text-accent">
        <ShieldCheck className="w-4 h-4 shrink-0" />
        <span>
          当前默认云端：<strong>{models?.default_cloud_provider || "-"}</strong> · 本地隐私通道：
          <strong>{models?.local_provider || "-"}</strong> · 本地模型不可用时严禁静默降级至云端。
        </span>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Left Vendor List */}
        <div className="lg:col-span-4 space-y-2">
          {allKeys.map((key) => {
            const p = providers[key];
            const preset = PRESETS[key];
            const isDefault = models?.default_cloud_provider === key || models?.local_provider === key;
            const isLocal = p?.is_local ?? preset?.kind === "ollama";
            return (
              <button
                key={key}
                onClick={() => loadProviderToForm(key)}
                data-testid={`provider-item-${key}`}
                className={`w-full text-left p-3.5 rounded-2xl border transition-all ${
                  selectedKey === key && !addingCustom
                    ? "bg-card border-accent shadow-card"
                    : "bg-card/60 border-border hover:bg-card"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    {isLocal ? <Cpu className="w-4 h-4 text-accent shrink-0" /> : <Cloud className="w-4 h-4 text-ink-muted shrink-0" />}
                    <span className="text-sm font-medium text-ink truncate">{p?.label || preset?.label || key}</span>
                  </div>
                  {isDefault && <Badge tone="accent">默认</Badge>}
                </div>
                <div className="flex items-center justify-between text-[11px] text-ink-subtle mt-1.5">
                  <span className="truncate">{p?.model || preset?.model || "未配置"}</span>
                  <span>{isLocal ? "本地" : p?.has_api_key ? "已配密钥" : "待配置"}</span>
                </div>
              </button>
            );
          })}

          <Button
            variant="secondary"
            className="w-full justify-center"
            onClick={() => {
              setAddingCustom(true);
              setCustomName("");
              setForm({
                label: "自定义供应商",
                kind: "openai_compatible",
                base_url: "https://",
                model: "",
                api_key: "",
                temperature: 0.4,
                max_tokens: 2048,
                max_context_tokens: 32768,
                timeout_sec: 60,
              });
            }}
          >
            <Plus className="w-4 h-4" />
            添加自定义供应商
          </Button>
        </div>

        {/* Right Provider Editor */}
        <Card className="lg:col-span-8 p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-border">
            <div>
              <h2 className="text-base font-semibold text-ink">
                {addingCustom ? "新增自定义模型供应商" : activeProv?.label || PRESETS[selectedKey]?.label || selectedKey}
              </h2>
              <p className="text-xs text-ink-subtle mt-0.5">
                {form.kind === "ollama" ? "本机运行，适合处理私密与高度敏感记忆" : "OpenAI 兼容接口，用于公开或已授权对话"}
              </p>
            </div>
            {!addingCustom && providers[selectedKey] && (
              <Button variant="secondary" size="sm" onClick={() => handleSwitchDefault(selectedKey)}>
                <CheckCircle2 className="w-3.5 h-3.5 text-accent" />
                设为默认
              </Button>
            )}
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            {addingCustom && (
              <div className="space-y-1.5">
                <label className="text-xs text-ink-muted">供应商标识（英文/数字）</label>
                <Input value={customName} onChange={(e) => setCustomName(e.target.value)} placeholder="如 my_openai" />
              </div>
            )}
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted">显示名称</label>
              <Input value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted">接口协议</label>
              <Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })} className="w-full">
                <option value="openai_compatible">OpenAI Compatible API</option>
                <option value="ollama">Ollama 本地协议</option>
              </Select>
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label className="text-xs text-ink-muted">API Base URL</label>
              <Input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://..." />
            </div>

            {form.kind !== "ollama" && (
              <div className="space-y-1.5 sm:col-span-2">
                <div className="flex items-center justify-between">
                  <label className="text-xs text-ink-muted inline-flex items-center gap-1">
                    <KeyRound className="w-3.5 h-3.5" />
                    API Key（存入系统凭据库）
                  </label>
                  {activeProv?.has_api_key && activeProv.masked_api_key && (
                    <div className="flex items-center gap-2 text-[11px] text-accent">
                      <span>已安全保存：{activeProv.masked_api_key}</span>
                      <button onClick={handleDeleteKey} className="text-danger hover:underline inline-flex items-center gap-0.5">
                        <Trash2 className="w-3 h-3" /> 清除
                      </button>
                    </div>
                  )}
                </div>
                <Input
                  type="password"
                  value={form.api_key}
                  onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                  placeholder={activeProv?.has_api_key ? "已配置，留空则保持原密钥不变" : "粘贴你的 API Key"}
                />
              </div>
            )}

            <div className="space-y-1.5 sm:col-span-2">
              <div className="flex items-center justify-between">
                <label className="text-xs text-ink-muted">模型名称</label>
                {!addingCustom && (
                  <button onClick={handleFetchModels} className="text-xs text-accent hover:underline inline-flex items-center gap-1">
                    <RefreshCw className="w-3 h-3" /> 获取远端模型列表
                  </button>
                )}
              </div>
              <Input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="例如 glm-4-flash / qwen2.5:7b" />
              {remoteModels.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {remoteModels.slice(0, 12).map((m) => (
                    <button
                      key={m}
                      onClick={() => setForm({ ...form, model: m })}
                      className="text-[11px] px-2.5 py-1 rounded-full bg-surface border border-border hover:border-accent text-ink"
                    >
                      {m}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {advancedMode && (
              <>
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted">Temperature ({form.temperature})</label>
                  <Input
                    type="number"
                    step="0.05"
                    min="0"
                    max="2"
                    value={form.temperature}
                    onChange={(e) => setForm({ ...form, temperature: parseFloat(e.target.value) || 0.4 })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted">最大输出长度 (max_tokens)</label>
                  <Input
                    type="number"
                    value={form.max_tokens}
                    onChange={(e) => setForm({ ...form, max_tokens: parseInt(e.target.value, 10) || 2048 })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted">上下文长度</label>
                  <Input
                    type="number"
                    value={form.max_context_tokens}
                    onChange={(e) => setForm({ ...form, max_context_tokens: parseInt(e.target.value, 10) || 32768 })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted">请求超时（秒）</label>
                  <Input
                    type="number"
                    value={form.timeout_sec}
                    onChange={(e) => setForm({ ...form, timeout_sec: parseFloat(e.target.value) || 60 })}
                  />
                </div>
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-2">
            <Button variant="primary" onClick={handleSaveProvider} disabled={busy} data-testid="save-provider-btn">
              保存配置
            </Button>
            {!addingCustom && (
              <Button variant="secondary" onClick={handleTest} disabled={busy} data-testid="test-provider-btn">
                <Zap className="w-3.5 h-3.5" />
                测试连接
              </Button>
            )}
          </div>

          {testState && (
            <div
              className={`p-3 rounded-xl text-xs border ${
                testState.ok
                  ? "bg-accent-soft border-accent/30 text-accent"
                  : "bg-danger-soft border-danger/30 text-danger"
              }`}
            >
              {testState.message} {testState.latency_ms ? `(${testState.latency_ms} ms)` : ""}
            </div>
          )}
        </Card>
      </div>

      {/* Embedding Configuration Card */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-ink flex items-center gap-2">
              <Sliders className="w-4 h-4 text-accent" />
              向量模型（Embedding）与显存调度
            </h2>
            <p className="text-xs text-ink-muted mt-0.5">
              切换模型或维度时会在影子目录重建 FAISS 索引并校验通过后原子替换，失败自动保留旧索引。
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-ink-subtle">
            <Badge>维度 {models?.embedding.dimension || "-"}</Badge>
            <Badge>内存 {models?.embedding.rss_mb ?? 0} MB</Badge>
            <Badge>显存 {models?.embedding.vram_mb ?? 0} MB</Badge>
          </div>
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">向量模式</label>
            <Select value={embBackend} onChange={(e) => setEmbBackend(e.target.value)} className="w-full">
              <option value="local-hash">本地轻量模式（零下载、毫秒级）</option>
              <option value="bge-m3">本地 BGE-M3（多语言深度语义）</option>
              <option value="custom">自定义本地 SentenceTransformer</option>
            </Select>
          </div>
          {embBackend === "local-hash" ? (
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted">轻量向量维度</label>
              <Select value={String(embDim)} onChange={(e) => setEmbDim(Number(e.target.value))} className="w-full">
                <option value="256">256 维</option>
                <option value="384">384 维</option>
                <option value="512">512 维</option>
              </Select>
            </div>
          ) : (
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted">模型名称 / 本地路径</label>
              <Input value={embModel} onChange={(e) => setEmbModel(e.target.value)} placeholder="BAAI/bge-m3" />
            </div>
          )}
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">推理设备（8GB 显存友好）</label>
            <Select value={embDevice} onChange={(e) => setEmbDevice(e.target.value)} className="w-full">
              <option value="auto">自动检测（GPU 优先，不足回落 CPU）</option>
              <option value="cpu">强制 CPU 推理</option>
              <option value="cuda">优先 CUDA GPU</option>
            </Select>
          </div>
        </div>

        <div className="flex flex-wrap gap-2.5">
          <Button variant="primary" size="sm" onClick={() => handleEmbeddingAction("apply")} disabled={busy}>
            应用并原子重建索引
          </Button>
          <Button variant="secondary" size="sm" onClick={() => handleEmbeddingAction("unload")} disabled={busy}>
            卸载模型释放显存
          </Button>
        </div>
      </Card>
    </div>
  );
}
