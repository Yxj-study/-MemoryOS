import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  Cpu,
  Dices,
  ExternalLink,
  FileUp,
  Loader2,
  RefreshCw,
  Shield,
  SlidersHorizontal,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import {
  AVATAR_STYLE_OPTIONS,
  VendorLogo,
  ZhiqiuAvatar,
  type AvatarStyleKey,
} from "@/components/BrandArt";
import { useAppStore } from "@/store/useAppStore";

interface OllamaProbe {
  running: boolean;
  base_url: string;
  models: string[];
  chat_models: string[];
}

interface HardwareInfo {
  os_name: string;
  cpu_cores: number;
  ram_total_gb: number;
  gpu_name: string | null;
  vram_total_gb: number;
  ollama_running: boolean;
  recommended_mode: "light" | "balanced" | "local_only";
  recommended_reason: string;
}

interface ProviderOption {
  id: string;
  title: string;
  runTag: "本地运行" | "云端运行";
  needsKey: boolean;
  traits: string;
  privacyNote: string;
  base_url: string;
  defaultModel: string;
  kind: "ollama" | "openai_compatible";
  docsUrl: string;
}

const RANDOM_AI_NAMES: Array<{ name: string; nickname: string }> = [
  { name: "拾光", nickname: "小光" },
  { name: "星野", nickname: "阿星" },
  { name: "林间", nickname: "小林" },
  { name: "清浅", nickname: "浅浅" },
  { name: "远山", nickname: "山山" },
  { name: "未央", nickname: "小央" },
  { name: "松风", nickname: "阿松" },
  { name: "朝露", nickname: "露露" },
  { name: "栖木", nickname: "小木" },
  { name: "知微", nickname: "微微" },
];

const SPEAKING_STYLES: Array<{ id: string; title: string; desc: string; value: string }> = [
  { id: "warm", title: "温暖陪伴", desc: "柔和克制、有耐心，像安静倾听的老友", value: "自然温暖、克制有共情、尊重边界" },
  { id: "calm", title: "理性沉静", desc: "条理清晰、重视时间脉络与事实依据", value: "理性沉静、结构清晰、重事实与时间脉络" },
  { id: "light", title: "轻快温和", desc: "带一点恰到好处的轻松与幽默感", value: "轻快温和、略带克制幽默、鼓励表达" },
  { id: "concise", title: "简明直接", desc: "少废话、直给重点，适合高效复盘", value: "简洁直接、重点突出、避免冗长寒暄" },
];

const RUN_MODES: Array<{ id: "light" | "balanced" | "local_only"; title: string; badge: string; desc: string }> = [
  { id: "light", title: "轻量模式", badge: "无独显/手机推荐", desc: "低内存本地检索 + 按需配置云端大模型，普通办公电脑与手机流畅运行。" },
  { id: "balanced", title: "均衡模式", badge: "中等配置推荐", desc: "本地语义/混合检索，按需在云端与本机模型之间切换。" },
  { id: "local_only", title: "完全本地模式", badge: "隐私优先", desc: "仅使用本机 Ollama 与本地检索，禁止自动向任何云端发送请求。" },
];

const PROVIDER_OPTIONS: ProviderOption[] = [
  {
    id: "ollama_local",
    title: "Ollama 本地模型",
    runTag: "本地运行",
    needsKey: false,
    traits: "在你的电脑本地运行开源模型（如 Qwen、DeepSeek），离线可用、无按量调用费用。",
    privacyNote: "对话与私密记忆在本机处理，不主动发往第三方云端；实际安全性仍取决于本机系统与环境安全。",
    base_url: "http://127.0.0.1:11434",
    defaultModel: "qwen3.5:9b",
    kind: "ollama",
    docsUrl: "https://ollama.com/",
  },
  {
    id: "zhipu",
    title: "智谱 GLM",
    runTag: "云端运行",
    needsKey: true,
    traits: "中文表达自然流畅，提供免费/轻量高性价比模型档位，适合日常陪伴与长文整理。",
    privacyNote: "请求发往智谱云端接口；默认仅用于公开或经你明确授权的对话，API Key 仅保存在本机安全凭据区。",
    base_url: "https://open.bigmodel.cn/api/paas/v4",
    defaultModel: "glm-4-flash",
    kind: "openai_compatible",
    docsUrl: "https://open.bigmodel.cn/",
  },
  {
    id: "deepseek",
    title: "DeepSeek",
    runTag: "云端运行",
    needsKey: true,
    traits: "逻辑推理与长程回顾归纳能力强，适合深度复盘与跨时期观点梳理。",
    privacyNote: "请求发往 DeepSeek 云端接口；默认仅用于公开或显式授权对话，API Key 仅存本机安全凭据区。",
    base_url: "https://api.deepseek.com/v1",
    defaultModel: "deepseek-chat",
    kind: "openai_compatible",
    docsUrl: "https://platform.deepseek.com/",
  },
  {
    id: "qwen",
    title: "通义千问 Qwen",
    runTag: "云端运行",
    needsKey: true,
    traits: "中文知识面广、长上下文稳定，适合多轮历史对话汇总与检索问答。",
    privacyNote: "请求发往阿里云百炼/DashScope 接口；默认仅用于公开或显式授权对话，API Key 仅存本机。",
    base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    defaultModel: "qwen-plus",
    kind: "openai_compatible",
    docsUrl: "https://bailian.console.aliyun.com/",
  },
  {
    id: "openai_compat",
    title: "OpenAI / 自定义兼容接口",
    runTag: "云端运行",
    needsKey: true,
    traits: "支持 OpenAI 官方或任意遵循 OpenAI 接口标准的第三方/自建模型服务。",
    privacyNote: "数据仅发往你自行指定的 API 地址，请确认目标服务端点可信。",
    base_url: "https://api.openai.com/v1",
    defaultModel: "gpt-4o-mini",
    kind: "openai_compatible",
    docsUrl: "https://platform.openai.com/",
  },
];

export function OnboardingModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [step, setStep] = useState(1);
  const [userName, setUserName] = useState("");
  const [aiName, setAiName] = useState("");
  const [aiNickname, setAiNickname] = useState("");
  const [avatarStyle, setAvatarStyle] = useState<AvatarStyleKey>("wutong-teal");
  const [speakingStyleId, setSpeakingStyleId] = useState("warm");
  const [runMode, setRunMode] = useState<"light" | "balanced" | "local_only">("balanced");

  const [selectedProvider, setSelectedProvider] = useState<string>("ollama_local");
  const [skipModel, setSkipModel] = useState(false);
  const [customUrl, setCustomUrl] = useState("https://api.openai.com/v1");
  const [selectedModel, setSelectedModel] = useState("qwen3.5:9b");
  const [apiKey, setApiKey] = useState("");
  const [ollamaInfo, setOllamaInfo] = useState<OllamaProbe | null>(null);
  const [hwInfo, setHwInfo] = useState<HardwareInfo | null>(null);
  const [probingOllama, setProbingOllama] = useState(false);

  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);

  const { setActivePage, showToast } = useAppStore();
  const qc = useQueryClient();

  const probeEnvironment = async () => {
    setProbingOllama(true);
    try {
      const [oll, hw] = await Promise.all([
        apiFetch<OllamaProbe>("/api/v1/models/ollama-status").catch(() => ({
          running: false,
          base_url: "http://127.0.0.1:11434",
          models: [],
          chat_models: [],
        })),
        apiFetch<HardwareInfo>("/api/v1/system/hardware").catch(() => null),
      ]);
      setOllamaInfo(oll);
      if (hw) {
        setHwInfo(hw);
        setRunMode(hw.recommended_mode);
        if (!oll.running && hw.recommended_mode === "light" && selectedProvider === "ollama_local") {
          setSelectedProvider("zhipu");
          setSelectedModel("glm-4-flash");
        }
      }
      if (oll.running && oll.chat_models.length > 0 && selectedProvider === "ollama_local") {
        setSelectedModel(oll.chat_models[0]);
      }
    } finally {
      setProbingOllama(false);
    }
  };

  useEffect(() => {
    if (open && step === 5) {
      probeEnvironment();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, step]);

  if (!open) return null;

  const activeAiName = aiName.trim() || "拾忆";
  const activeUserName = userName.trim();
  const activeOption = PROVIDER_OPTIONS.find((p) => p.id === selectedProvider) || PROVIDER_OPTIONS[0];
  const activeStyle = SPEAKING_STYLES.find((s) => s.id === speakingStyleId) || SPEAKING_STYLES[0];

  const handleRandomName = () => {
    const pool = RANDOM_AI_NAMES.filter((item) => item.name !== aiName.trim());
    const pick = pool[Math.floor(Math.random() * pool.length)] || RANDOM_AI_NAMES[0];
    setAiName(pick.name);
    setAiNickname(pick.nickname);
  };

  const handleSelectProvider = (opt: ProviderOption) => {
    setSkipModel(false);
    setSelectedProvider(opt.id);
    setTestResult(null);
    if (opt.id === "ollama_local" && ollamaInfo?.chat_models?.length) {
      setSelectedModel(ollamaInfo.chat_models[0]);
    } else {
      setSelectedModel(opt.defaultModel);
    }
    setCustomUrl(opt.base_url);
  };

  const handleSaveAndTest = async () => {
    if (skipModel) {
      setTestResult({ ok: true, message: "已选择暂不配置模型，你仍可离线记录、搜索和整理记忆，稍后随时在「模型设置」中添加。" });
      return;
    }
    setTesting(true);
    setTestResult(null);
    try {
      await apiFetch(`/api/v1/models/providers/${activeOption.id}`, {
        method: "PUT",
        body: JSON.stringify({
          kind: activeOption.kind,
          label: activeOption.title,
          base_url: activeOption.id === "openai_compat" ? customUrl.trim() : activeOption.base_url,
          model: selectedModel.trim() || activeOption.defaultModel,
          api_key: activeOption.needsKey && apiKey.trim() ? apiKey.trim() : null,
        }),
      });
      const res = await apiFetch<{ ok: boolean; message: string }>(
        `/api/v1/models/providers/${activeOption.id}/test`,
        { method: "POST" }
      );
      setTestResult(res);
    } catch (e) {
      setTestResult({ ok: false, message: (e as Error).message });
    } finally {
      setTesting(false);
    }
  };

  const finish = async (goImport = false) => {
    setSaving(true);
    try {
      await apiFetch("/api/v1/onboarding/complete", {
        method: "POST",
        body: JSON.stringify({
          user_name: activeUserName,
          ai_name: activeAiName,
          ai_nickname: aiNickname.trim(),
          avatar_style: avatarStyle,
          speaking_style: activeStyle.value,
          run_mode: runMode,
          user_address: activeUserName || "你",
          default_provider: skipModel ? null : selectedProvider,
        }),
      });
      await qc.invalidateQueries({ queryKey: ["settings"] });
      await qc.invalidateQueries({ queryKey: ["home-summary"] });
      await qc.invalidateQueries({ queryKey: ["identity"] });
      await qc.invalidateQueries({ queryKey: ["onboarding"] });
      onClose();
      if (goImport) {
        setActivePage("data");
      }
      showToast(`欢迎来到拾忆${activeUserName ? `，${activeUserName}` : ""}`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/45 backdrop-blur-[2px] flex items-center justify-center p-3 sm:p-4 overflow-y-auto"
      data-testid="onboarding-modal"
    >
      <Card
        className={`w-full ${step === 5 ? "max-w-2xl" : "max-w-xl"} p-5 sm:p-7 shadow-soft overflow-hidden transition-all my-auto`}
      >
        {/* Progress & Skip */}
        <div className="flex items-center justify-between text-xs text-ink-subtle mb-4">
          <span className="font-medium">初始化个人记忆空间 · 第 {step} / 8 步</span>
          <button onClick={() => finish(false)} className="hover:text-ink transition-colors">
            暂时跳过
          </button>
        </div>

        <div className="h-1 w-full bg-surface rounded-full overflow-hidden mb-5">
          <div
            className="h-full bg-gradient-to-r from-accent to-autumn transition-all duration-300"
            style={{ width: `${(step / 8) * 100}%` }}
          />
        </div>

        <AnimatePresence mode="wait">
          <motion.div
            key={step}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.18 }}
          >
            {step === 1 && (
              <div className="text-center py-3 space-y-4">
                <ZhiqiuAvatar size={76} styleKey={avatarStyle} breathing className="mx-auto" />
                <div className="space-y-2">
                  <h2 className="text-2xl font-serif font-semibold text-ink tracking-tight">欢迎来到拾忆。</h2>
                  <p className="text-xs font-medium text-autumn tracking-wide">让记忆独立于模型，让经历跨越时间。</p>
                  <p className="text-sm text-ink-muted leading-relaxed max-w-md mx-auto pt-1">
                    这是一处完全属于你的私人数字记忆空间。无需注册账号，不依赖开发者服务器，初始记忆库完全空白，所有经历与设定只保存在你的设备里。
                  </p>
                </div>
                <div className="inline-flex items-center gap-2 text-xs text-accent bg-accent-soft px-3.5 py-2 rounded-full">
                  <Shield className="w-3.5 h-3.5" />
                  <span>本地优先 · 自主选模型 · 数据可随时导出带走</span>
                </div>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-4">
                <div className="flex items-center gap-3">
                  <ZhiqiuAvatar size={46} styleKey={avatarStyle} />
                  <div>
                    <h2 className="text-xl font-serif font-semibold text-ink">设置你的昵称</h2>
                    <p className="text-xs text-ink-muted mt-0.5">我会在首页和日常对话里用这个称呼向你问候，随时可改。</p>
                  </div>
                </div>
                <Input
                  autoFocus
                  value={userName}
                  onChange={(e) => setUserName(e.target.value)}
                  placeholder="输入你希望被称呼的名字（例如：小林 / Alex）"
                  className="h-11 text-base"
                  data-testid="onboarding-username"
                />
              </div>
            )}

            {step === 3 && (
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-3">
                    <ZhiqiuAvatar size={48} styleKey={avatarStyle} breathing />
                    <div>
                      <h2 className="text-xl font-serif font-semibold text-ink">为你的 AI 伙伴命名</h2>
                      <p className="text-xs text-ink-muted mt-0.5">每个用户都可以自由命名，未来更换底层大模型也会延续这个身份。</p>
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={handleRandomName}
                    data-testid="onboarding-random-name"
                    className="shrink-0"
                  >
                    <Dices className="w-3.5 h-3.5 text-autumn" />
                    随机灵感
                  </Button>
                </div>

                <div className="grid sm:grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <label className="text-xs text-ink-muted font-medium">AI 伙伴名称</label>
                    <Input
                      value={aiName}
                      onChange={(e) => setAiName(e.target.value)}
                      placeholder="例如：拾光、星野、林间..."
                      data-testid="onboarding-ainame"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-xs text-ink-muted font-medium">平时亲切的昵称（可选）</label>
                    <Input
                      value={aiNickname}
                      onChange={(e) => setAiNickname(e.target.value)}
                      placeholder="例如：小光、阿星..."
                      data-testid="onboarding-ainickname"
                    />
                  </div>
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="space-y-4">
                <div>
                  <h2 className="text-xl font-serif font-semibold text-ink">选择 {activeAiName} 的头像与交流风格</h2>
                  <p className="text-xs text-ink-muted mt-0.5">这些设定保存在你的独立人格档案中，之后随时可调整。</p>
                </div>

                <div className="space-y-2">
                  <label className="text-xs text-ink-muted font-medium">专属梧桐叶头像</label>
                  <div className="grid grid-cols-4 gap-2.5">
                    {AVATAR_STYLE_OPTIONS.map((opt) => {
                      const active = avatarStyle === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setAvatarStyle(opt.id)}
                          className={`relative p-2.5 rounded-2xl border flex flex-col items-center gap-1.5 transition-all ${
                            active
                              ? "bg-accent-soft/75 border-accent shadow-card"
                              : "bg-canvas border-border hover:bg-surface"
                          }`}
                        >
                          {active && (
                            <span className="absolute top-1.5 right-1.5 w-4 h-4 rounded-full bg-accent text-accent-fg flex items-center justify-center">
                              <Check className="w-2.5 h-2.5" />
                            </span>
                          )}
                          <ZhiqiuAvatar size={38} styleKey={opt.id} />
                          <span className="text-[11px] font-medium text-ink">{opt.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-xs text-ink-muted font-medium">交流风格偏好</label>
                  <div className="grid sm:grid-cols-2 gap-2">
                    {SPEAKING_STYLES.map((st) => {
                      const active = speakingStyleId === st.id;
                      return (
                        <button
                          key={st.id}
                          type="button"
                          onClick={() => setSpeakingStyleId(st.id)}
                          className={`relative p-3 rounded-2xl border text-left transition-all ${
                            active
                              ? "bg-accent-soft/75 border-accent shadow-card"
                              : "bg-canvas border-border hover:bg-surface"
                          }`}
                        >
                          {active && (
                            <span className="absolute top-2.5 right-2.5 w-4 h-4 rounded-full bg-accent text-accent-fg flex items-center justify-center">
                              <Check className="w-2.5 h-2.5" />
                            </span>
                          )}
                          <div className="text-xs font-semibold text-ink">{st.title}</div>
                          <div className="text-[11px] text-ink-muted mt-0.5">{st.desc}</div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {step === 5 && (
              <div className="space-y-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-xl font-serif font-semibold text-ink">为 {activeAiName} 选择运行模式与模型</h2>
                    <p className="text-xs text-ink-muted mt-0.5">
                      无需独显或 Ollama 也能使用；你可以选择自己的云端 API、本机 Ollama，或先跳过。
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={probeEnvironment}
                    className="text-[11px] text-accent hover:underline inline-flex items-center gap-1 shrink-0 pt-1"
                  >
                    <RefreshCw className={`w-3 h-3 ${probingOllama ? "animate-spin" : ""}`} />
                    检测本机环境
                  </button>
                </div>

                {hwInfo && (
                  <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-surface border border-border text-[11px] text-ink-muted">
                    <Cpu className="w-3.5 h-3.5 text-accent shrink-0" />
                    <span className="truncate">
                      {hwInfo.os_name} · {hwInfo.cpu_cores} 核{hwInfo.ram_total_gb ? ` · ${hwInfo.ram_total_gb}GB 内存` : ""}
                      {hwInfo.gpu_name ? ` · ${hwInfo.gpu_name}` : " · 无独立显卡"} — {hwInfo.recommended_reason}
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-3 gap-2">
                  {RUN_MODES.map((m) => {
                    const active = runMode === m.id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => {
                          setRunMode(m.id);
                          if (m.id === "local_only") {
                            handleSelectProvider(PROVIDER_OPTIONS[0]);
                          }
                        }}
                        className={`p-2.5 rounded-xl border text-left transition-all ${
                          active ? "bg-autumn-soft/65 border-autumn" : "bg-canvas border-border hover:bg-surface"
                        }`}
                      >
                        <div className="text-xs font-semibold text-ink">{m.title}</div>
                        <div className="text-[10px] text-autumn font-medium mt-0.5">{m.badge}</div>
                      </button>
                    );
                  })}
                </div>

                <div className="grid sm:grid-cols-2 gap-2.5">
                  {PROVIDER_OPTIONS.map((opt) => {
                    const active = !skipModel && selectedProvider === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => handleSelectProvider(opt)}
                        className={`relative p-2.5 rounded-2xl border text-left transition-all flex items-start gap-2.5 ${
                          active
                            ? "bg-accent-soft/75 border-accent shadow-card"
                            : "bg-canvas border-border hover:bg-surface"
                        }`}
                      >
                        {active && (
                          <span className="absolute top-2 right-2 w-4 h-4 rounded-full bg-accent text-accent-fg flex items-center justify-center">
                            <Check className="w-2.5 h-2.5" />
                          </span>
                        )}
                        <VendorLogo providerKey={opt.id} size={26} />
                        <div className="min-w-0 flex-1 pr-4">
                          <div className="text-xs font-semibold text-ink truncate">{opt.title}</div>
                          <div className="flex flex-wrap gap-1 mt-1">
                            <Badge tone={opt.runTag === "本地运行" ? "accent" : "neutral"}>{opt.runTag}</Badge>
                            {opt.needsKey && <Badge tone="warm">需要 API Key</Badge>}
                            {opt.id === "ollama_local" && ollamaInfo && (
                              <Badge tone={ollamaInfo.running ? "accent" : "neutral"}>
                                {ollamaInfo.running ? `已运行 · ${ollamaInfo.chat_models.length} 模型` : "未运行"}
                              </Badge>
                            )}
                          </div>
                        </div>
                      </button>
                    );
                  })}

                  <button
                    type="button"
                    onClick={() => {
                      setSkipModel(true);
                      setTestResult(null);
                    }}
                    className={`relative p-2.5 rounded-2xl border text-left transition-all flex items-start gap-2.5 ${
                      skipModel
                        ? "bg-autumn-soft/75 border-autumn shadow-card"
                        : "bg-canvas border-dashed border-border hover:bg-surface"
                    }`}
                  >
                    {skipModel && (
                      <span className="absolute top-2 right-2 w-4 h-4 rounded-full bg-autumn text-white flex items-center justify-center">
                        <Check className="w-2.5 h-2.5" />
                      </span>
                    )}
                    <div className="w-6.5 h-6.5 rounded-lg bg-surface text-ink-muted flex items-center justify-center shrink-0">
                      <SlidersHorizontal className="w-3.5 h-3.5" />
                    </div>
                    <div className="min-w-0 pr-4">
                      <div className="text-xs font-semibold text-ink">暂不配置模型</div>
                      <div className="text-[11px] text-ink-muted mt-0.5">先离线记录、检索与整理记忆</div>
                    </div>
                  </button>
                </div>

                {!skipModel && (
                  <div className="p-3 rounded-2xl bg-surface/80 border border-border space-y-1 text-xs">
                    <div className="text-ink leading-relaxed">{activeOption.traits}</div>
                    <div className="text-ink-muted leading-relaxed">隐私边界：{activeOption.privacyNote}</div>
                  </div>
                )}
              </div>
            )}

            {step === 6 && (
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-xl font-serif font-semibold text-ink">配置个人模型连接</h2>
                    <p className="text-xs text-ink-muted mt-0.5">
                      {skipModel
                        ? "你已选择暂不配置模型，可直接下一步；后续随时可在「模型设置」添加。"
                        : `填入你自己的 ${activeOption.title} 配置，密钥仅保存在你的本机安全区，绝不上传至开发者。`}
                    </p>
                  </div>
                  {!skipModel && (
                    <a
                      href={activeOption.docsUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs text-accent hover:underline inline-flex items-center gap-1 shrink-0"
                    >
                      官方获取指引
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>

                {!skipModel && (
                  <div className="space-y-3">
                    {activeOption.id === "ollama_local" && ollamaInfo?.running && ollamaInfo.chat_models.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs text-ink-muted">本机已安装模型：</span>
                        {ollamaInfo.chat_models.map((m) => (
                          <button
                            key={m}
                            type="button"
                            onClick={() => setSelectedModel(m)}
                            className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                              selectedModel === m
                                ? "bg-accent text-accent-fg border-accent"
                                : "bg-card text-ink border-border hover:border-accent"
                            }`}
                          >
                            {m}
                          </button>
                        ))}
                      </div>
                    )}

                    {activeOption.id === "openai_compat" && (
                      <div className="space-y-1">
                        <label className="text-xs text-ink-muted">API Base URL</label>
                        <Input
                          value={customUrl}
                          onChange={(e) => setCustomUrl(e.target.value)}
                          placeholder="https://api.openai.com/v1"
                        />
                      </div>
                    )}

                    <div className="space-y-1">
                      <label className="text-xs text-ink-muted">模型名称</label>
                      <Input
                        value={selectedModel}
                        onChange={(e) => setSelectedModel(e.target.value)}
                        placeholder={activeOption.defaultModel || "输入模型名称"}
                      />
                    </div>

                    {activeOption.needsKey && (
                      <div className="space-y-1">
                        <label className="text-xs text-ink-muted">个人 API Key（可选，留空可先跳过）</label>
                        <Input
                          type="password"
                          value={apiKey}
                          onChange={(e) => setApiKey(e.target.value)}
                          placeholder={`粘贴你的 ${activeOption.title} API Key`}
                        />
                      </div>
                    )}

                    <Button variant="primary" onClick={handleSaveAndTest} disabled={testing}>
                      {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      {testing ? "正在测试连接..." : "保存并测试连接"}
                    </Button>
                  </div>
                )}

                {testResult && (
                  <div
                    className={`p-3 rounded-2xl text-xs border leading-relaxed ${
                      testResult.ok
                        ? "bg-accent-soft border-accent/30 text-accent"
                        : "bg-autumn-soft border-autumn/30 text-warm"
                    }`}
                  >
                    {testResult.message}
                  </div>
                )}
              </div>
            )}

            {step === 7 && (
              <div className="space-y-4">
                <div className="w-11 h-11 rounded-2xl bg-autumn-soft text-autumn flex items-center justify-center">
                  <FileUp className="w-5 h-5" />
                </div>
                <h2 className="text-xl font-serif font-semibold text-ink">导入历史记录（可选）</h2>
                <p className="text-sm text-ink-muted leading-relaxed">
                  如果你在 ChatGPT、Markdown 笔记或文本文件里留存过往日的对话与感悟，完成后可直接用「7 步导入向导」带入拾忆，自动保留原始时间线。
                </p>
                <p className="text-xs text-ink-subtle">也可以直接跳过，先从今天的第一段记录开始。</p>
              </div>
            )}

            {step === 8 && (
              <div className="text-center py-3 space-y-4">
                <ZhiqiuAvatar size={74} styleKey={avatarStyle} breathing className="mx-auto" />
                <div className="space-y-1.5">
                  <h2 className="text-2xl font-serif font-semibold text-ink">
                    欢迎回家{activeUserName ? `，${activeUserName}` : ""}。
                  </h2>
                  <p className="text-sm text-ink-muted max-w-md mx-auto leading-relaxed">
                    我是 {activeAiName}
                    {aiNickname.trim() ? `（${aiNickname.trim()}）` : ""}。你的个人记忆空间已经准备好——无论以后更换电脑、手机还是大模型，属于你的记忆都会留在这里。
                  </p>
                </div>
                <div className="inline-flex items-center gap-1.5 text-xs text-accent">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>空白独立记忆库就绪</span>
                </div>
              </div>
            )}
          </motion.div>
        </AnimatePresence>

        {/* Footer Actions */}
        <div className="flex items-center justify-between mt-6 pt-4 border-t border-border">
          {step > 1 ? (
            <Button variant="ghost" onClick={() => setStep(step - 1)}>
              上一步
            </Button>
          ) : (
            <div />
          )}

          <div className="flex gap-2">
            {step === 7 && (
              <Button variant="secondary" onClick={() => finish(true)} disabled={saving}>
                完成并去导入
              </Button>
            )}
            {step < 8 ? (
              <Button variant="primary" onClick={() => setStep(step + 1)} data-testid="onboarding-next">
                下一步
                <ArrowRight className="w-4 h-4" />
              </Button>
            ) : (
              <Button variant="primary" onClick={() => finish(false)} disabled={saving} data-testid="onboarding-finish">
                {saving ? "正在进入..." : `和 ${aiNickname.trim() || activeAiName} 开始`}
              </Button>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
