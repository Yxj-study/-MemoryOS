import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  CheckCircle2,
  Cpu,
  ExternalLink,
  Info,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  Shield,
  Sliders,
  Trash2,
  Zap,
} from "lucide-react";
import { apiFetch, type ModelsResponse, type ProviderInfo } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select, Switch } from "@/components/ui/primitives";
import { VendorLogo } from "@/components/BrandArt";

interface OllamaStatus {
  running: boolean;
  base_url: string;
  models: string[];
  chat_models: string[];
  embed_models: string[];
}

interface VendorPreset {
  label: string;
  kind: "openai_compatible" | "ollama";
  base_url: string;
  model: string;
  runTag: "本地运行" | "云端运行";
  needsKey: boolean;
  traits: string;
  privacyNote: string;
}

const PRESETS: Record<string, VendorPreset> = {
  ollama_local: {
    label: "Ollama 本地模型",
    kind: "ollama",
    base_url: "http://127.0.0.1:11434",
    model: "qwen3.5:9b",
    runTag: "本地运行",
    needsKey: false,
    traits: "在本机 GPU/CPU 上运行开源模型，离线可用、无按量调用费用，适合日常私密记忆对话。",
    privacyNote: "文本在本机回环接口处理，不主动发往第三方云端；实际隐私边界仍取决于本机系统与运行环境安全。",
  },
  zhipu: {
    label: "智谱 GLM",
    kind: "openai_compatible",
    base_url: "https://open.bigmodel.cn/api/paas/v4",
    model: "glm-4-flash",
    runTag: "云端运行",
    needsKey: true,
    traits: "中文语义与日常陪伴表达自然流畅，提供轻量化高性价比模型档位。",
    privacyNote: "对话内容将发往智谱开放平台云端接口；默认仅用于公开或经你明确授权的对话，API Key 仅保存在本机系统凭据管理器。",
  },
  deepseek: {
    label: "DeepSeek",
    kind: "openai_compatible",
    base_url: "https://api.deepseek.com/v1",
    model: "deepseek-chat",
    runTag: "云端运行",
    needsKey: true,
    traits: "逻辑推理与长程回顾归纳表现突出，适合整理复杂经历与观点演变。",
    privacyNote: "对话内容将发往 DeepSeek 云端接口；默认仅用于公开或经你明确授权的对话，API Key 仅保存在本机系统凭据管理器。",
  },
  qwen: {
    label: "通义千问 Qwen",
    kind: "openai_compatible",
    base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    model: "qwen-plus",
    runTag: "云端运行",
    needsKey: true,
    traits: "中文知识全面、长上下文稳定，适合多轮历史记忆归纳与综合问答。",
    privacyNote: "对话内容将发往阿里云 DashScope 接口；默认仅用于公开或经你明确授权的对话，API Key 仅保存在本机系统凭据管理器。",
  },
  openai_compat: {
    label: "OpenAI Compatible",
    kind: "openai_compatible",
    base_url: "https://api.openai.com/v1",
    model: "gpt-4o-mini",
    runTag: "云端运行",
    needsKey: true,
    traits: "标准 OpenAI 协议入口，可对接 OpenAI、中转网关或你自建的兼容推理服务。",
    privacyNote: "请求发往下方你自行指定的 Base URL，请确认目标服务可信并遵守其数据政策。",
  },
};

const VENDOR_DOCS_URLS: Record<string, string> = {
  ollama_local: "https://ollama.com/",
  zhipu: "https://open.bigmodel.cn/",
  deepseek: "https://platform.deepseek.com/",
  qwen: "https://bailian.console.aliyun.com/",
  openai_compat: "https://platform.openai.com/",
};

function displayProviderName(key: string, label?: string): string {
  const preset = PRESETS[key];
  if (label && label.trim() && label.trim().toLowerCase() !== key.toLowerCase()) {
    return label.trim();
  }
  return preset?.label || label || key;
}

export function ModelsPage() {
  const { showToast } = useAppStore();
  const qc = useQueryClient();

  const [advancedMode, setAdvancedMode] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string>("ollama_local");
  const [customName, setCustomName] = useState("");
  const [addingCustom, setAddingCustom] = useState(false);

  const [form, setForm] = useState({
    label: PRESETS.ollama_local.label,
    kind: "ollama",
    base_url: PRESETS.ollama_local.base_url,
    model: PRESETS.ollama_local.model,
    api_key: "",
    temperature: 0.4,
    max_tokens: 2048,
    max_context_tokens: 32768,
    timeout_sec: 120,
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

  const { data: ollamaStatus, refetch: refetchOllama, isFetching: probingOllama } = useQuery({
    queryKey: ["ollama-status"],
    queryFn: () => apiFetch<OllamaStatus>("/api/v1/models/ollama-status"),
  });

  const { data: hardware, refetch: refetchHardware } = useQuery({
    queryKey: ["hardware"],
    queryFn: () =>
      apiFetch<{
        os_name: string;
        cpu_cores: number;
        ram_total_gb: number;
        gpu_name: string | null;
        vram_total_gb: number;
        disk_free_gb: number;
        recommended_mode: "light" | "balanced" | "local_only";
        recommended_reason: string;
        current_run_mode: "light" | "balanced" | "local_only";
      }>("/api/v1/system/hardware"),
  });

  const handleSetRunMode = async (mode: "light" | "balanced" | "local_only") => {
    try {
      await apiFetch("/api/v1/system/run-mode", {
        method: "PUT",
        body: JSON.stringify({ run_mode: mode }),
      });
      await refetchHardware();
      await qc.invalidateQueries({ queryKey: ["settings"] });
      showToast(
        mode === "local_only"
          ? "已切换至「完全本地模式」：严禁自动发送请求至云端"
          : mode === "light"
            ? "已切换至「轻量模式」：低内存占用，适合无独显电脑与手机"
            : "已切换至「均衡模式」",
        "ok"
      );
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const providers = models?.registered_providers || {};
  const activeProv: ProviderInfo | undefined = providers[selectedKey];
  const activePreset = PRESETS[selectedKey];

  useEffect(() => {
    if (selectedKey === "ollama_local" && providers.ollama_local) {
      setForm((prev) => ({
        ...prev,
        base_url: providers.ollama_local.base_url || PRESETS.ollama_local.base_url,
        model: providers.ollama_local.model || ollamaStatus?.chat_models?.[0] || PRESETS.ollama_local.model,
      }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [models]);

  const loadProviderToForm = (key: string) => {
    setSelectedKey(key);
    setAddingCustom(false);
    setTestState(null);
    setRemoteModels([]);
    const p = providers[key];
    const preset = PRESETS[key];
    setForm({
      label: displayProviderName(key, p?.label),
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
      showToast("请先输入自定义供应商标识", "error");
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
      showToast("模型配置已保存（密钥写入系统凭据库）", "ok");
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
        showToast(`检测到 ${res.models.length} 个可用模型`, "ok");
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
      showToast(`已将默认模型切换至 ${PRESETS[name]?.label || name}`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleDeleteKey = async () => {
    await apiFetch(`/api/v1/models/providers/${selectedKey}/key`, { method: "DELETE" });
    await qc.invalidateQueries({ queryKey: ["models"] });
    showToast("已从系统凭据管理器清除该 API Key", "ok");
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
      showToast(action === "unload" ? "已释放 Embedding 模型占用" : "Embedding 配置已生效并完成索引重建", "ok");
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
          <p className="text-xs text-ink-muted mt-1 leading-relaxed">
            无需编辑配置文件。API Key 由操作系统凭据库托管，不存入浏览器缓存；暂不配置模型时也可正常记录、检索和备份记忆。
          </p>
        </div>
        <Switch checked={advancedMode} onChange={setAdvancedMode} label="高级参数" />
      </div>

      {/* Hardware Profile & 3 Run Modes */}
      <Card className="p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-ink">
            <Cpu className="w-4 h-4 text-accent" />
            <span>硬件适配与运行模式</span>
          </div>
          {hardware && (
            <span className="text-[11px] text-ink-muted">
              {hardware.os_name} · {hardware.cpu_cores} 核
              {hardware.ram_total_gb ? ` · ${hardware.ram_total_gb}GB 内存` : ""}
              {hardware.gpu_name ? ` · ${hardware.gpu_name} (${hardware.vram_total_gb}GB)` : " · 无独立显卡"}
            </span>
          )}
        </div>
        <div className="grid sm:grid-cols-3 gap-2.5">
          {(
            [
              {
                id: "light",
                title: "轻量模式",
                desc: "无独显/办公电脑/手机推荐：低内存本地检索 + 按需云端对话",
              },
              {
                id: "balanced",
                title: "均衡模式",
                desc: "中等配置推荐：本地 Embedding 语义检索 + 自由切换云端/本地模型",
              },
              {
                id: "local_only",
                title: "完全本地模式",
                desc: "隐私优先：仅本机 Ollama 与本地检索，禁止请求发往云端",
              },
            ] as const
          ).map((item) => {
            const active = (hardware?.current_run_mode || "balanced") === item.id;
            const recommended = hardware?.recommended_mode === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSetRunMode(item.id)}
                className={`relative p-3 rounded-2xl border text-left transition-all ${
                  active ? "bg-accent-soft/75 border-accent shadow-card" : "bg-canvas border-border hover:bg-surface"
                }`}
              >
                {active && (
                  <span className="absolute top-2.5 right-2.5 w-4 h-4 rounded-full bg-accent text-accent-fg flex items-center justify-center">
                    <Check className="w-2.5 h-2.5" />
                  </span>
                )}
                <div className="flex items-center gap-1.5 pr-5">
                  <span className="text-xs font-semibold text-ink">{item.title}</span>
                  {recommended && <Badge tone="warm">推荐</Badge>}
                </div>
                <p className="text-[11px] text-ink-muted mt-1 leading-relaxed">{item.desc}</p>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Live Local Ollama Detection & Routing Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-2xl bg-surface border border-border text-xs text-ink-muted">
        <div className="flex flex-wrap items-center gap-2.5">
          <Shield className="w-4 h-4 text-accent shrink-0" />
          <span>
            默认云端：
            <strong className="text-ink">
              {models?.default_cloud_provider
                ? displayProviderName(models.default_cloud_provider, providers[models.default_cloud_provider]?.label)
                : "未设定"}
            </strong>{" "}
            · 本地通道：
            <strong className="text-ink">
              {displayProviderName(
                models?.local_provider || "ollama_local",
                providers[models?.local_provider || "ollama_local"]?.label
              )}
            </strong>
          </span>
          <Badge tone={ollamaStatus?.running ? "accent" : "neutral"}>
            {ollamaStatus?.running
              ? `本机 Ollama 运行中（检测到 ${ollamaStatus.chat_models.length} 个对话模型）`
              : "未检测到本机 Ollama 运行"}
          </Badge>
        </div>
        <button
          onClick={() => refetchOllama()}
          className="text-xs text-accent hover:underline inline-flex items-center gap-1"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${probingOllama ? "animate-spin" : ""}`} />
          重新检测
        </button>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Left Vendor Cards with Official-Style SVG Logos & Selected Checkmark */}
        <div className="lg:col-span-5 space-y-2.5">
          {allKeys.map((key) => {
            const p = providers[key];
            const preset = PRESETS[key];
            const isSelected = selectedKey === key && !addingCustom;
            const isDefault = models?.default_cloud_provider === key || models?.local_provider === key;
            const isLocal = p?.is_local ?? preset?.kind === "ollama";
            const needsKey = !isLocal;

            return (
              <button
                key={key}
                onClick={() => loadProviderToForm(key)}
                data-testid={`provider-item-${key}`}
                className={`relative w-full text-left p-3.5 rounded-2xl border transition-all flex items-start gap-3 ${
                  isSelected
                    ? "bg-accent-soft/75 border-accent shadow-card"
                    : "bg-card border-border hover:bg-surface/60"
                }`}
              >
                {isSelected && (
                  <span className="absolute top-3 right-3 w-5 h-5 rounded-full bg-accent text-accent-fg flex items-center justify-center">
                    <Check className="w-3 h-3" />
                  </span>
                )}
                <VendorLogo providerKey={key} size={32} />
                <div className="min-w-0 flex-1 pr-6">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-ink truncate">
                      {displayProviderName(key, p?.label)}
                    </span>
                    {isDefault && <Badge tone="accent">当前默认</Badge>}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                    <Badge tone={isLocal ? "accent" : "neutral"}>{isLocal ? "本地运行" : "云端运行"}</Badge>
                    {needsKey && (
                      <Badge tone={p?.has_api_key ? "accent" : "warm"}>
                        {p?.has_api_key ? "已配密钥" : "需要 API Key"}
                      </Badge>
                    )}
                    <span className="text-[11px] text-ink-subtle truncate">{p?.model || preset?.model || ""}</span>
                  </div>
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
              setTestState(null);
              setForm({
                label: "自定义 OpenAI Compatible",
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
            添加自定义 OpenAI Compatible 入口
          </Button>
        </div>

        {/* Right Provider Detail, Privacy Note & Config Form */}
        <Card className="lg:col-span-7 p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3.5 border-b border-border">
            <div className="flex items-center gap-3">
              <VendorLogo providerKey={addingCustom ? "custom" : selectedKey} size={34} />
              <div>
                <h2 className="text-base font-semibold text-ink">
                  {addingCustom ? "新增自定义模型入口" : displayProviderName(selectedKey, activeProv?.label)}
                </h2>
                <p className="text-xs text-ink-muted mt-0.5">
                  {form.kind === "ollama" ? "本地回环服务 · 适合日常私密记忆" : "OpenAI 兼容接口 · 需有效 API Key"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {!addingCustom && VENDOR_DOCS_URLS[selectedKey] && (
                <a
                  href={VENDOR_DOCS_URLS[selectedKey]}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-accent hover:underline inline-flex items-center gap-1 px-2 py-1 rounded-lg hover:bg-accent-soft/50 transition-colors"
                >
                  官方申请指引
                  <ExternalLink className="w-3 h-3" />
                </a>
              )}
              {!addingCustom && providers[selectedKey] && (
                <Button variant="secondary" size="sm" onClick={() => handleSwitchDefault(selectedKey)}>
                  <CheckCircle2 className="w-3.5 h-3.5 text-accent" />
                  设为默认
                </Button>
              )}
            </div>
          </div>

          {/* Model Traits & Honest Privacy Explanation */}
          {!addingCustom && activePreset && (
            <div className="p-3.5 rounded-2xl bg-surface/75 border border-border/80 space-y-1.5 text-xs">
              <div className="flex items-start gap-2 text-ink leading-relaxed">
                <Info className="w-3.5 h-3.5 text-accent shrink-0 mt-0.5" />
                <span>{activePreset.traits}</span>
              </div>
              <div className="text-ink-muted pl-5.5 leading-relaxed">
                <strong>隐私边界说明：</strong>
                {activePreset.privacyNote}
              </div>
            </div>
          )}

          {/* Auto-detected local Ollama models picker */}
          {!addingCustom && selectedKey === "ollama_local" && ollamaStatus?.running && ollamaStatus.chat_models.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-xs font-medium text-ink-muted">本机已安装的 Ollama 对话模型（点击选用）：</div>
              <div className="flex flex-wrap gap-1.5">
                {ollamaStatus.chat_models.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setForm((f) => ({ ...f, model: m }))}
                    className={`text-xs px-3 py-1 rounded-full border transition-colors ${
                      form.model === m
                        ? "bg-accent text-accent-fg border-accent"
                        : "bg-canvas text-ink border-border hover:border-accent"
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="grid sm:grid-cols-2 gap-4">
            {addingCustom && (
              <div className="space-y-1.5">
                <label className="text-xs text-ink-muted font-medium">供应商标识（英文/数字）</label>
                <Input value={customName} onChange={(e) => setCustomName(e.target.value)} placeholder="如 my_gateway" />
              </div>
            )}
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted font-medium">显示名称</label>
              <Input value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted font-medium">接口协议</label>
              <Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })} className="w-full">
                <option value="openai_compatible">OpenAI Compatible API</option>
                <option value="ollama">Ollama 本地协议</option>
              </Select>
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label className="text-xs text-ink-muted font-medium">API Base URL</label>
              <Input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://..." />
            </div>

            {form.kind !== "ollama" && (
              <div className="space-y-1.5 sm:col-span-2">
                <div className="flex items-center justify-between">
                  <label className="text-xs text-ink-muted font-medium inline-flex items-center gap-1">
                    <KeyRound className="w-3.5 h-3.5" />
                    API Key（写入系统凭据管理器）
                  </label>
                  {activeProv?.has_api_key && activeProv.masked_api_key && (
                    <div className="flex items-center gap-2 text-[11px] text-accent">
                      <span>已保存：{activeProv.masked_api_key}</span>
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
                  placeholder={activeProv?.has_api_key ? "已保存密钥，留空则保持不变" : "粘贴你的 API Key"}
                />
              </div>
            )}

            <div className="space-y-1.5 sm:col-span-2">
              <div className="flex items-center justify-between">
                <label className="text-xs text-ink-muted font-medium">模型名称</label>
                {!addingCustom && (
                  <button onClick={handleFetchModels} className="text-xs text-accent hover:underline inline-flex items-center gap-1">
                    <RefreshCw className="w-3 h-3" /> 获取远端模型列表
                  </button>
                )}
              </div>
              <Input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="如 glm-4-flash / qwen3.5:9b" />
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
                  <label className="text-xs text-ink-muted font-medium">Temperature ({form.temperature})</label>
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
                  <label className="text-xs text-ink-muted font-medium">最大输出长度</label>
                  <Input
                    type="number"
                    value={form.max_tokens}
                    onChange={(e) => setForm({ ...form, max_tokens: parseInt(e.target.value, 10) || 2048 })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted font-medium">上下文长度</label>
                  <Input
                    type="number"
                    value={form.max_context_tokens}
                    onChange={(e) => setForm({ ...form, max_context_tokens: parseInt(e.target.value, 10) || 32768 })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs text-ink-muted font-medium">请求超时（秒）</label>
                  <Input
                    type="number"
                    value={form.timeout_sec}
                    onChange={(e) => setForm({ ...form, timeout_sec: parseFloat(e.target.value) || 60 })}
                  />
                </div>
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <Button variant="primary" onClick={handleSaveProvider} disabled={busy} data-testid="save-provider-btn">
              {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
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
              向量检索模型（Embedding）与内存状态
            </h2>
            <p className="text-xs text-ink-muted mt-0.5">
              切换模型或维度时会在影子目录重建 FAISS 索引并校验后原子切换；失败时自动保留原有索引。
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <Badge>维度 {models?.embedding.dimension || "-"}</Badge>
            <Badge>内存 {models?.embedding.rss_mb ?? 0} MB</Badge>
            <Badge>显存 {models?.embedding.vram_mb ?? 0} MB</Badge>
          </div>
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted font-medium">向量引擎</label>
            <Select value={embBackend} onChange={(e) => setEmbBackend(e.target.value)} className="w-full">
              <option value="local-hash">本地轻量模式（零下载、毫秒级）</option>
              <option value="bge-m3">本地 BGE-M3（多语言深度语义）</option>
              <option value="custom">自定义本地模型</option>
            </Select>
          </div>
          {embBackend === "local-hash" ? (
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted font-medium">轻量向量维度</label>
              <Select value={String(embDim)} onChange={(e) => setEmbDim(Number(e.target.value))} className="w-full">
                <option value="256">256 维</option>
                <option value="384">384 维</option>
                <option value="512">512 维</option>
              </Select>
            </div>
          ) : (
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted font-medium">模型名称 / 本地路径</label>
              <Input value={embModel} onChange={(e) => setEmbModel(e.target.value)} placeholder="BAAI/bge-m3" />
            </div>
          )}
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted font-medium">推理设备</label>
            <Select value={embDevice} onChange={(e) => setEmbDevice(e.target.value)} className="w-full">
              <option value="auto">自动选择（GPU 优先，不足回落 CPU）</option>
              <option value="cpu">强制 CPU</option>
              <option value="cuda">优先 CUDA GPU</option>
            </Select>
          </div>
        </div>

        <div className="flex flex-wrap gap-2.5">
          <Button variant="primary" size="sm" onClick={() => handleEmbeddingAction("apply")} disabled={busy}>
            应用并原子重建索引
          </Button>
          <Button variant="secondary" size="sm" onClick={() => handleEmbeddingAction("unload")} disabled={busy}>
            卸载模型释放内存
          </Button>
        </div>
      </Card>
    </div>
  );
}
