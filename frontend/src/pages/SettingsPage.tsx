import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Palette, Shield, Sparkles, User } from "lucide-react";
import { apiFetch, type AppSettings } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select, Switch, Textarea } from "@/components/ui/primitives";

export function SettingsPage({ onReopenOnboarding }: { onReopenOnboarding: () => void }) {
  const { setTheme, setFontSize, showToast } = useAppStore();
  const qc = useQueryClient();

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => apiFetch<AppSettings>("/api/v1/settings"),
  });

  const { data: identity } = useQuery({
    queryKey: ["identity"],
    queryFn: () =>
      apiFetch<{
        ai_name: string;
        persona_description: string;
        language_style: string;
        user_address: string;
        humor_level: number;
        version: number;
      }>("/api/v1/identity"),
  });

  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<Record<string, unknown>>("/api/v1/stats"),
  });

  const [displayName, setDisplayName] = useState("");
  const [avatarText, setAvatarText] = useState("拾");
  const [bio, setBio] = useState("");
  const [themeVal, setThemeVal] = useState<"light" | "dark">("light");
  const [fontVal, setFontVal] = useState<"sm" | "md" | "lg">("md");
  const [autoExtract, setAutoExtract] = useState(true);
  const [allowCloudPrivate, setAllowCloudPrivate] = useState(false);
  const [autoBackup, setAutoBackup] = useState(false);

  const [aiName, setAiName] = useState("拾忆");
  const [userAddress, setUserAddress] = useState("你");
  const [personaDesc, setPersonaDesc] = useState("");
  const [langStyle, setLangStyle] = useState("");
  const [humor, setHumor] = useState(0.35);

  useEffect(() => {
    if (settings) {
      setDisplayName(settings.user_profile.display_name || "");
      setAvatarText(settings.user_profile.avatar_text || "拾");
      setBio(settings.user_profile.bio || "");
      setThemeVal(settings.appearance.theme);
      setFontVal(settings.appearance.font_size);
      setAutoExtract(settings.behavior.auto_extract_memory);
      setAllowCloudPrivate(settings.behavior.allow_private_to_cloud);
      setAutoBackup(settings.behavior.auto_backup_enabled);
    }
  }, [settings]);

  useEffect(() => {
    if (identity) {
      setAiName(identity.ai_name);
      setUserAddress(identity.user_address);
      setPersonaDesc(identity.persona_description);
      setLangStyle(identity.language_style);
      setHumor(identity.humor_level);
    }
  }, [identity]);

  const saveGeneral = async () => {
    await apiFetch("/api/v1/settings", {
      method: "PATCH",
      body: JSON.stringify({
        display_name: displayName.trim(),
        avatar_text: avatarText.trim() || "拾",
        bio: bio.trim(),
        theme: themeVal,
        font_size: fontVal,
        auto_extract_memory: autoExtract,
        allow_private_to_cloud: allowCloudPrivate,
        auto_backup_enabled: autoBackup,
      }),
    });
    setTheme(themeVal);
    setFontSize(fontVal);
    await qc.invalidateQueries({ queryKey: ["settings"] });
    await qc.invalidateQueries({ queryKey: ["home-summary"] });
    showToast("系统设置已保存", "ok");
  };

  const saveIdentity = async () => {
    await apiFetch("/api/v1/identity", {
      method: "PATCH",
      body: JSON.stringify({
        ai_name: aiName.trim() || "拾忆",
        user_address: userAddress.trim() || "你",
        persona_description: personaDesc.trim(),
        language_style: langStyle.trim(),
        humor_level: humor,
        change_note: "在系统设置中更新 AI 身份与交互风格",
      }),
    });
    await qc.invalidateQueries({ queryKey: ["identity"] });
    await qc.invalidateQueries({ queryKey: ["shared-memories"] });
    await qc.invalidateQueries({ queryKey: ["home-summary"] });
    showToast("AI 独立人格档案已升级至新版本", "ok");
  };

  return (
    <div className="max-w-4xl mx-auto px-6 py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-serif font-semibold text-ink">系统设置</h1>
          <p className="text-xs text-ink-muted mt-1">管理个人资料、AI 独立人格、视觉主题、隐私边界与运行状态。</p>
        </div>
        <Button variant="secondary" size="sm" onClick={onReopenOnboarding}>
          重新查看首次引导
        </Button>
      </div>

      {/* User Profile & Appearance */}
      <Card className="p-6 space-y-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-ink">
          <User className="w-4 h-4 text-accent" />
          <span>个人资料与外观</span>
        </div>
        <div className="grid sm:grid-cols-3 gap-4">
          <div className="space-y-1.5 sm:col-span-2">
            <label className="text-xs text-ink-muted">我的称呼（用于首页问候）</label>
            <Input value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="如：杰少" data-testid="settings-displayname" />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">头像字标</label>
            <Input maxLength={2} value={avatarText} onChange={(e) => setAvatarText(e.target.value)} />
          </div>
          <div className="space-y-1.5 sm:col-span-3">
            <label className="text-xs text-ink-muted">个人简介</label>
            <Input value={bio} onChange={(e) => setBio(e.target.value)} placeholder="一句话描述当下的自己（可选）" />
          </div>
        </div>

        <div className="grid sm:grid-cols-2 gap-4 pt-2 border-t border-border/70">
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted flex items-center gap-1">
              <Palette className="w-3.5 h-3.5" /> 界面主题
            </label>
            <Select
              value={themeVal}
              onChange={(e) => {
                const v = e.target.value as "light" | "dark";
                setThemeVal(v);
                setTheme(v);
              }}
              className="w-full"
            >
              <option value="light">浅色模式（暖白与青绿 · 默认）</option>
              <option value="dark">深色模式（深灰蓝与柔和高光）</option>
            </Select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">正文字体大小</label>
            <Select
              value={fontVal}
              onChange={(e) => {
                const v = e.target.value as "sm" | "md" | "lg";
                setFontVal(v);
                setFontSize(v);
              }}
              className="w-full"
            >
              <option value="sm">紧凑（小）</option>
              <option value="md">舒适（标准）</option>
              <option value="lg">宽松（大）</option>
            </Select>
          </div>
        </div>

        {/* Privacy & Automation */}
        <div className="space-y-3 pt-2 border-t border-border/70">
          <div className="flex items-center gap-2 text-xs font-semibold text-ink-muted">
            <Shield className="w-3.5 h-3.5 text-accent" />
            <span>隐私与自动化开关</span>
          </div>
          <div className="flex flex-col gap-3">
            <Switch checked={autoExtract} onChange={setAutoExtract} label="对话后自动提取候选记忆（需确认后入库）" />
            <Switch checked={autoBackup} onChange={setAutoBackup} label="启用定期本地备份提醒" />
            <Switch
              checked={allowCloudPrivate}
              onChange={setAllowCloudPrivate}
              label="允许在显式授权下将普通「私人」记忆发往云端（高度敏感记忆始终严禁出网，本地不可用时永不静默降级）"
            />
          </div>
        </div>

        <Button variant="primary" size="sm" onClick={saveGeneral} data-testid="save-settings-btn">
          保存外观与隐私设置
        </Button>
      </Card>

      {/* AI Persona Settings */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Sparkles className="w-4 h-4 text-warm" />
            <span>AI 独立身份与人格档案</span>
          </div>
          <Badge tone="accent">当前版本 v{identity?.version || 1}</Badge>
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">AI 名称</label>
            <Input value={aiName} onChange={(e) => setAiName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">对你的称呼习惯</label>
            <Input value={userAddress} onChange={(e) => setUserAddress(e.target.value)} />
          </div>
          <div className="space-y-1.5 sm:col-span-2">
            <label className="text-xs text-ink-muted">人格定位描述</label>
            <Textarea rows={2} value={personaDesc} onChange={(e) => setPersonaDesc(e.target.value)} />
          </div>
          <div className="space-y-1.5 sm:col-span-2">
            <label className="text-xs text-ink-muted">语言风格</label>
            <Input value={langStyle} onChange={(e) => setLangStyle(e.target.value)} />
          </div>
        </div>

        <Button variant="primary" size="sm" onClick={saveIdentity}>
          更新 AI 身份档案
        </Button>
      </Card>

      {/* Runtime & Storage Info */}
      <Card className="p-5 space-y-2 text-xs text-ink-muted">
        <div className="font-semibold text-ink">系统运行状态与版本信息</div>
        <div>软件版本：MemoryOS（拾忆）v{settings?.version || "0.2.0"} · 本地回环监听（127.0.0.1）</div>
        <div className="font-mono">数据目录：{settings?.data_dir || "-"}</div>
        <div>
          活跃记忆：{String(stats?.memories_active ?? 0)} 条 · 对话：{String(stats?.conversations ?? 0)} 段 · 时代快照：
          {String(stats?.snapshots ?? 0)} 个 · 向量索引：{String(stats?.embedding_model ?? "-")} ({String(stats?.embedding_dim ?? "-")} 维)
        </div>
      </Card>
    </div>
  );
}
