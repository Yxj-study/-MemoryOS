import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Laptop, Palette, QrCode, Shield, Smartphone, Sparkles, Trash2, User } from "lucide-react";
import { apiFetch, type AppSettings } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select, Switch, Textarea } from "@/components/ui/primitives";
import { AVATAR_STYLE_OPTIONS, ZhiqiuAvatar, type AvatarStyleKey } from "@/components/BrandArt";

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
        ai_nickname?: string;
        avatar_style?: string;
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
  const [aiNickname, setAiNickname] = useState("");
  const [avatarStyle, setAvatarStyle] = useState<AvatarStyleKey>("wutong-teal");
  const [userAddress, setUserAddress] = useState("你");
  const [personaDesc, setPersonaDesc] = useState("");
  const [langStyle, setLangStyle] = useState("");
  const [pairCodeData, setPairCodeData] = useState<{
    code: string;
    server_url: string;
    expires_at: string;
    qr_payload: string;
  } | null>(null);
  const [pairBusy, setPairBusy] = useState(false);

  const { data: syncStatus, refetch: refetchSync } = useQuery({
    queryKey: ["sync-status"],
    queryFn: () =>
      apiFetch<{
        lan_sync_enabled: boolean;
        lan_ip?: string;
        suggested_server_url?: string;
        devices: Array<{
          device_id: string;
          device_name: string;
          platform: string;
          paired_at: string;
          last_seen_at: string;
          revoked: number;
        }>;
      }>("/api/v1/sync/status"),
  });

  const handleInitPair = async () => {
    setPairBusy(true);
    try {
      const res = await apiFetch<{ code: string; server_url: string; expires_at: string; qr_payload: string }>(
        "/api/v1/sync/pair/init",
        { method: "POST", body: JSON.stringify({ port: Number(window.location.port) || 8000, ttl_seconds: 300 }) }
      );
      setPairCodeData(res);
      showToast("已生成 5 分钟一次性局域网配对码（不含任何 API Key）", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setPairBusy(false);
    }
  };

  const handleRevokeDevice = async (deviceId: string) => {
    await apiFetch(`/api/v1/sync/devices/${deviceId}`, { method: "DELETE" });
    await refetchSync();
    showToast("已撤销该设备的局域网访问授权", "info");
  };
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
      setAiNickname(identity.ai_nickname || "");
      setAvatarStyle((identity.avatar_style as AvatarStyleKey) || "wutong-teal");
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
        ai_nickname: aiNickname.trim(),
        avatar_style: avatarStyle,
        user_address: userAddress.trim() || "你",
        persona_description: personaDesc.trim(),
        language_style: langStyle.trim(),
        humor_level: humor,
        change_note: "在系统设置中更新 AI 身份、头像与交互风格",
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
            <Input value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="如：小林" data-testid="settings-displayname" />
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

        <div className="grid sm:grid-cols-3 gap-4">
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">AI 名称</label>
            <Input value={aiName} onChange={(e) => setAiName(e.target.value)} placeholder="如：知秋" />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">亲切昵称（可选）</label>
            <Input value={aiNickname} onChange={(e) => setAiNickname(e.target.value)} placeholder="如：小秋" />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-ink-muted">对你的称呼习惯</label>
            <Input value={userAddress} onChange={(e) => setUserAddress(e.target.value)} />
          </div>
          <div className="space-y-2 sm:col-span-3">
            <label className="text-xs text-ink-muted">专属梧桐叶头像风格</label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              {AVATAR_STYLE_OPTIONS.map((opt) => {
                const active = avatarStyle === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setAvatarStyle(opt.id)}
                    className={`relative p-3 rounded-2xl border flex items-center gap-2.5 text-left transition-all ${
                      active ? "bg-accent-soft/75 border-accent shadow-card" : "bg-canvas border-border hover:bg-surface"
                    }`}
                  >
                    {active && (
                      <span className="absolute top-2 right-2 w-4 h-4 rounded-full bg-accent text-accent-fg flex items-center justify-center">
                        <Check className="w-2.5 h-2.5" />
                      </span>
                    )}
                    <ZhiqiuAvatar size={36} styleKey={opt.id} />
                    <div className="min-w-0 pr-3">
                      <div className="text-xs font-medium text-ink truncate">{opt.label}</div>
                      <div className="text-[10px] text-ink-subtle truncate">{opt.desc}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
          <div className="space-y-1.5 sm:col-span-3">
            <label className="text-xs text-ink-muted">人格定位描述</label>
            <Textarea rows={2} value={personaDesc} onChange={(e) => setPersonaDesc(e.target.value)} />
          </div>
          <div className="space-y-1.5 sm:col-span-3">
            <label className="text-xs text-ink-muted">语言风格</label>
            <Input value={langStyle} onChange={(e) => setLangStyle(e.target.value)} />
          </div>
        </div>

        <Button variant="primary" size="sm" onClick={saveIdentity}>
          更新 AI 身份档案
        </Button>
      </Card>

      {/* Multi-Device LAN Pairing & Revocable Authorization */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Laptop className="w-4 h-4 text-accent" />
            <span>手机端局域网配对与设备管理</span>
          </div>
          <Button variant="secondary" size="sm" onClick={handleInitPair} disabled={pairBusy} data-testid="desktop-init-pair-btn">
            <QrCode className="w-3.5 h-3.5 text-accent" />
            {pairBusy ? "生成中..." : "生成一次性配对码"}
          </Button>
        </div>
        <p className="text-xs text-ink-muted leading-relaxed">
          默认仅本机回环访问；仅在你主动配对时允许同一局域网下的手机端按需双向增量同步。配对码 5 分钟有效且单次作废，绝不包含长期 API Key。
        </p>

        {pairCodeData && (
          <div className="p-4 rounded-2xl bg-accent-soft/60 border border-accent/30 space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-ink-muted">一次性配对码（请在手机端「我的 → 电脑端局域网同步」输入）</span>
              <span className="font-mono text-base font-bold text-accent tracking-wider">{pairCodeData.code}</span>
            </div>
            <div className="font-mono text-[11px] text-ink-muted break-all">局域网地址：{pairCodeData.server_url}</div>
            <div className="text-[11px] text-ink-subtle">有效期至：{pairCodeData.expires_at.slice(0, 19).replace("T", " ")} UTC</div>
          </div>
        )}

        {syncStatus?.devices && syncStatus.devices.length > 0 && (
          <div className="space-y-2 pt-1">
            <div className="text-xs font-medium text-ink-muted">已授权设备列表</div>
            {syncStatus.devices.map((d) => (
              <div
                key={d.device_id}
                className="flex items-center justify-between gap-3 p-3 rounded-xl bg-surface border border-border text-xs"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Smartphone className="w-4 h-4 text-accent shrink-0" />
                  <div className="min-w-0">
                    <div className="font-medium text-ink truncate">
                      {d.device_name} <span className="text-ink-subtle font-normal">({d.platform})</span>
                    </div>
                    <div className="text-[11px] text-ink-subtle">
                      最近活跃：{d.last_seen_at.slice(0, 19).replace("T", " ")} · {d.revoked ? "已撤销" : "有效"}
                    </div>
                  </div>
                </div>
                {!d.revoked && (
                  <Button variant="ghost" size="sm" onClick={() => handleRevokeDevice(d.device_id)}>
                    <Trash2 className="w-3.5 h-3.5 text-danger" />
                    解除绑定
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Runtime & Storage Info */}
      <Card className="p-5 space-y-2 text-xs text-ink-muted">
        <div className="font-semibold text-ink">系统运行状态与隐私安全边界</div>
        <div>软件版本：MemoryOS（拾忆）v{settings?.version || "0.1.0-beta"} · 默认本地优先（127.0.0.1）</div>
        <div className="font-mono break-all">数据目录：{settings?.data_dir || "-"}</div>
        <div>
          活跃记忆：{String(stats?.memories_active ?? stats?.memories ?? 0)} 条 · 对话：{String(stats?.conversations ?? 0)} 段 · 时代快照：
          {String(stats?.snapshots ?? 0)} 个
        </div>
        <div className="text-[11px] text-ink-subtle pt-1">
          安全提示：界面访问锁屏与 AES-256-GCM 备份加密属于不同保护层；导出或迁移重要记忆时请使用加密备份口令。
        </div>
      </Card>
    </div>
  );
}
