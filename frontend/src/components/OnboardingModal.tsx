import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Cloud, Cpu, FileUp, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Button, Card, Input } from "@/components/ui/primitives";
import { useAppStore } from "@/store/useAppStore";

export function OnboardingModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [step, setStep] = useState(1);
  const [userName, setUserName] = useState("");
  const [aiName, setAiName] = useState("拾忆");
  const [provider, setProvider] = useState<"ollama_local" | "zhipu" | "deepseek" | "qwen">("ollama_local");
  const [apiKey, setApiKey] = useState("");
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);

  const { setActivePage, showToast } = useAppStore();
  const qc = useQueryClient();

  if (!open) return null;

  const handleSaveAndTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      if (provider !== "ollama_local" && apiKey.trim()) {
        const defaults: Record<string, { base_url: string; model: string; label: string }> = {
          zhipu: { base_url: "https://open.bigmodel.cn/api/paas/v4", model: "glm-4-flash", label: "智谱 GLM" },
          deepseek: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", label: "DeepSeek" },
          qwen: { base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-plus", label: "通义千问" },
        };
        const d = defaults[provider];
        await apiFetch(`/api/v1/models/providers/${provider}`, {
          method: "PUT",
          body: JSON.stringify({
            kind: "openai_compatible",
            label: d.label,
            base_url: d.base_url,
            model: d.model,
            api_key: apiKey.trim(),
          }),
        });
      }
      const res = await apiFetch<{ ok: boolean; message: string }>(
        `/api/v1/models/providers/${provider}/test`,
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
          user_name: userName.trim(),
          ai_name: aiName.trim() || "拾忆",
          user_address: userName.trim() || "你",
          default_provider: provider,
        }),
      });
      await qc.invalidateQueries({ queryKey: ["settings"] });
      await qc.invalidateQueries({ queryKey: ["home-summary"] });
      await qc.invalidateQueries({ queryKey: ["onboarding"] });
      onClose();
      if (goImport) {
        setActivePage("data");
      }
      showToast("初始化完成，欢迎来到拾忆", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" data-testid="onboarding-modal">
      <Card className="w-full max-w-lg p-7 shadow-soft">
        <div className="flex items-center justify-between text-xs text-ink-subtle mb-5">
          <span>首次启动引导 · 第 {step} / 7 步</span>
          <button onClick={() => finish(false)} className="hover:text-ink transition-colors">
            暂时跳过
          </button>
        </div>

        <div className="h-1 w-full bg-surface rounded-full overflow-hidden mb-6">
          <div className="h-full bg-accent transition-all duration-300" style={{ width: `${(step / 7) * 100}%` }} />
        </div>

        {step === 1 && (
          <div className="space-y-3">
            <div className="w-11 h-11 rounded-2xl bg-accent-soft text-accent flex items-center justify-center">
              <Sparkles className="w-5 h-5" />
            </div>
            <h2 className="text-xl font-semibold text-ink font-serif">欢迎来到拾忆 · MemoryOS</h2>
            <p className="text-sm text-ink-muted leading-relaxed">
              这是一个面向数十年的私人数字记忆空间。你的历史对话、人生节点与想法变化都以开放格式保存在本机，不绑定单一模型，也不依赖特定电脑。
            </p>
            <div className="flex items-center gap-2 text-xs text-accent bg-accent-soft px-3 py-2 rounded-xl">
              <ShieldCheck className="w-4 h-4 shrink-0" />
              <span>私密记忆默认仅在本地处理，绝不静默上传云端。</span>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-ink">你希望我怎么称呼你？</h2>
            <p className="text-xs text-ink-muted">这将用于首页问候与日常对话，随时可在系统设置中修改。</p>
            <Input
              value={userName}
              onChange={(e) => setUserName(e.target.value)}
              placeholder="例如：杰少、阿明，或留空"
              data-testid="onboarding-username"
            />
          </div>
        )}

        {step === 3 && (
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-ink">给你的 AI 记忆伙伴取一个名字</h2>
            <p className="text-xs text-ink-muted">它的人格档案与模型权重彻底分离，未来更换大模型依然延续你们的共同记忆。</p>
            <Input
              value={aiName}
              onChange={(e) => setAiName(e.target.value)}
              placeholder="默认：拾忆"
              data-testid="onboarding-ainame"
            />
          </div>
        )}

        {step === 4 && (
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-ink">选择常用模型通道（可选）</h2>
            <p className="text-xs text-ink-muted">即使暂不配置模型，你依然可以自由记录、检索、整理时间轴和备份记忆。</p>
            <div className="grid grid-cols-2 gap-2.5 pt-1">
              {[
                { id: "ollama_local", title: "本地 Ollama", desc: "隐私完全留在本地", icon: Cpu },
                { id: "zhipu", title: "智谱 GLM", desc: "中文理解均衡", icon: Cloud },
                { id: "deepseek", title: "DeepSeek", desc: "高性价比推理", icon: Cloud },
                { id: "qwen", title: "通义千问 Qwen", desc: "长上下文稳定", icon: Cloud },
              ].map((opt) => (
                <button
                  key={opt.id}
                  onClick={() => setProvider(opt.id as typeof provider)}
                  className={`p-3 rounded-xl border text-left transition-all ${
                    provider === opt.id
                      ? "border-accent bg-accent-soft/60"
                      : "border-border bg-canvas hover:bg-surface"
                  }`}
                >
                  <opt.icon className="w-4 h-4 text-accent mb-1.5" />
                  <div className="text-sm font-medium text-ink">{opt.title}</div>
                  <div className="text-[11px] text-ink-muted mt-0.5">{opt.desc}</div>
                </button>
              ))}
            </div>
            {provider !== "ollama_local" && (
              <div className="pt-2 space-y-1.5">
                <label className="text-xs text-ink-muted">API Key（将直接存入系统凭据管理器，不存浏览器）</label>
                <Input
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="可现在填写，也可稍后在「模型设置」中配置"
                />
              </div>
            )}
          </div>
        )}

        {step === 5 && (
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-ink">测试模型连接</h2>
            <p className="text-xs text-ink-muted">点击下方按钮探测所选模型通道；如暂时跳过，也可直接进入下一步。</p>
            <Button variant="primary" onClick={handleSaveAndTest} disabled={testing}>
              {testing ? "正在检测连接..." : "测试当前模型连接"}
            </Button>
            {testResult && (
              <div
                className={`p-3 rounded-xl text-xs border ${
                  testResult.ok
                    ? "bg-accent-soft border-accent/30 text-accent"
                    : "bg-warm-soft border-warm/30 text-warm"
                }`}
              >
                {testResult.message}
              </div>
            )}
          </div>
        )}

        {step === 6 && (
          <div className="space-y-3">
            <div className="w-10 h-10 rounded-xl bg-warm-soft text-warm flex items-center justify-center">
              <FileUp className="w-5 h-5" />
            </div>
            <h2 className="text-lg font-semibold text-ink">是否需要导入历史记忆？</h2>
            <p className="text-xs text-ink-muted leading-relaxed">
              你可以直接拖拽导入 ChatGPT 导出的 ZIP / conversations.json，或 Markdown、Word、TXT 笔记；也可以先进入主界面体验，随时再到「数据管理」导入。
            </p>
          </div>
        )}

        {step === 7 && (
          <div className="space-y-3">
            <div className="w-10 h-10 rounded-xl bg-accent-soft text-accent flex items-center justify-center">
              <CheckCircle2 className="w-5 h-5" />
            </div>
            <h2 className="text-lg font-semibold text-ink">一切准备就绪</h2>
            <p className="text-xs text-ink-muted leading-relaxed">
              你的数字记忆空间「{aiName || "拾忆"}」已经建立。你可以现在开始对话、写下今天的一条记忆，或直接导入历史记录。
            </p>
          </div>
        )}

        <div className="flex items-center justify-between mt-7 pt-4 border-t border-border">
          {step > 1 ? (
            <Button variant="ghost" onClick={() => setStep(step - 1)}>
              上一步
            </Button>
          ) : (
            <div />
          )}

          <div className="flex gap-2">
            {step === 6 && (
              <Button variant="secondary" onClick={() => finish(true)} disabled={saving}>
                完成并去导入记录
              </Button>
            )}
            {step < 7 ? (
              <Button variant="primary" onClick={() => setStep(step + 1)} data-testid="onboarding-next">
                下一步
                <ArrowRight className="w-4 h-4" />
              </Button>
            ) : (
              <Button variant="primary" onClick={() => finish(false)} disabled={saving} data-testid="onboarding-finish">
                {saving ? "正在进入..." : "进入拾忆空间"}
              </Button>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
