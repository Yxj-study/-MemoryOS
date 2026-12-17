import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronRight,
  Cpu,
  Database,
  Download,
  Heart,
  Laptop,
  Link2,
  Loader2,
  RefreshCw,
  Settings,
  Shield,
  Smartphone,
  Unlink,
  Wifi,
  WifiOff,
} from "lucide-react";
import { apiFetch, getResolvedEngineMode, type AppSettings } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { ZhiqiuAvatar } from "@/components/BrandArt";
import { localDb } from "@/engine/localDb";
import { getOrCreateDeviceId, loadSyncPairing, type SyncPairingConfig } from "@/engine/platform";
import {
  checkPairedDesktopOnline,
  pairWithDesktop,
  syncWithPairedDesktop,
  unpairDesktopLocally,
} from "@/engine/syncClient";

export function MobileMePage() {
  const { setActivePage, showToast } = useAppStore();
  const qc = useQueryClient();
  const engineMode = getResolvedEngineMode();

  const [pairing, setPairing] = useState<SyncPairingConfig | null>(() => loadSyncPairing());
  const [desktopOnline, setDesktopOnline] = useState<boolean>(false);
  const [showPairForm, setShowPairForm] = useState(false);
  const [serverUrl, setServerUrl] = useState("http://192.168.1.100:8000");
  const [pairCode, setPairCode] = useState("");
  const [deviceName, setDeviceName] = useState("我的手机");
  const [syncing, setSyncing] = useState(false);
  const [pairingBusy, setPairingBusy] = useState(false);
  const [lastSyncNote, setLastSyncNote] = useState<string | null>(null);

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => apiFetch<AppSettings>("/api/v1/settings"),
  });

  const { data: identity } = useQuery({
    queryKey: ["identity"],
    queryFn: () =>
      apiFetch<{ ai_name: string; ai_nickname?: string; avatar_style?: string; speaking_style?: string }>(
        "/api/v1/identity"
      ),
  });

  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<{ memories: number; conversations: number; pending_sync?: number }>("/api/v1/stats"),
  });

  useEffect(() => {
    if (!pairing) return;
    checkPairedDesktopOnline().then(setDesktopOnline);
  }, [pairing]);

  const handlePairSubmit = async () => {
    // Allow pasting full QR JSON payload directly into pairCode box for convenience
    let targetUrl = serverUrl.trim();
    let targetCode = pairCode.trim();
    if (targetCode.startsWith("{")) {
      try {
        const parsed = JSON.parse(targetCode) as { server_url?: string; code?: string };
        if (parsed.server_url) targetUrl = parsed.server_url;
        if (parsed.code) targetCode = parsed.code;
      } catch {
        // treat as plain code
      }
    }
    if (!targetUrl || !targetCode) {
      showToast("请填写电脑端局域网地址和一次性配对码", "error");
      return;
    }
    setPairingBusy(true);
    try {
      const cfg = await pairWithDesktop({ serverUrl: targetUrl, code: targetCode, deviceName });
      setPairing(cfg);
      setDesktopOnline(true);
      setShowPairForm(false);
      setPairCode("");
      showToast("配对成功，已建立可撤销设备信任关系", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setPairingBusy(false);
    }
  };

  const handleSyncNow = async () => {
    setSyncing(true);
    setLastSyncNote(null);
    try {
      const res = await syncWithPairedDesktop();
      setDesktopOnline(res.desktopOnline);
      setPairing(loadSyncPairing());
      setLastSyncNote(res.message);
      await qc.invalidateQueries();
      showToast(res.message, res.ok ? "ok" : "info");
    } finally {
      setSyncing(false);
    }
  };

  const handleUnpair = () => {
    unpairDesktopLocally();
    setPairing(null);
    setDesktopOnline(false);
    setLastSyncNote(null);
    showToast("已解除本机与电脑端的配对（本地记忆保留）", "info");
  };

  const handleLocalExport = async () => {
    try {
      const bundle = await localDb.exportFullOpenBundle();
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `memoryos_local_backup_${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      showToast("已导出开放 JSON 个人记忆包（不含任何 API Key）", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const displayName = settings?.user_profile.display_name || "我的记忆空间";
  const aiName = identity?.ai_name || "拾忆";
  const aiNick = identity?.ai_nickname ? `（${identity.ai_nickname}）` : "";

  return (
    <div className="max-w-lg mx-auto px-4 py-5 space-y-4 pb-8" data-testid="mobile-me-page">
      {/* User & Companion Header Card */}
      <Card className="p-4 flex items-center gap-3.5">
        <ZhiqiuAvatar size={56} styleKey={identity?.avatar_style} breathing />
        <div className="min-w-0 flex-1">
          <div className="text-base font-serif font-semibold text-ink truncate">{displayName}</div>
          <div className="text-xs text-ink-muted mt-0.5 truncate">
            AI 伙伴：{aiName}
            {aiNick}
          </div>
          <div className="flex flex-wrap gap-1.5 mt-2">
            <Badge tone="accent">{stats?.memories ?? 0} 条记忆</Badge>
            <Badge tone="neutral">{stats?.conversations ?? 0} 段对话</Badge>
            <Badge tone="warm">{engineMode === "standalone-local" ? "本机独立库" : "桌面引擎"}</Badge>
          </div>
        </div>
      </Card>

      {/* LAN Pairing & Incremental Sync Card */}
      <Card className="p-4 space-y-3" data-testid="mobile-sync-card">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Laptop className="w-4 h-4 text-accent" />
            <span>电脑端局域网同步</span>
          </div>
          {pairing ? (
            <Badge tone={desktopOnline ? "accent" : "neutral"}>
              {desktopOnline ? (
                <span className="inline-flex items-center gap-1">
                  <Wifi className="w-3 h-3" /> 电脑在线
                </span>
              ) : (
                <span className="inline-flex items-center gap-1">
                  <WifiOff className="w-3 h-3" /> 电脑离线（本地可用）
                </span>
              )}
            </Badge>
          ) : (
            <Badge tone="neutral">未配对 · 完全独立</Badge>
          )}
        </div>

        <p className="text-xs text-ink-muted leading-relaxed">
          电脑关机时手机仍可独立记录、搜索与对话；同一局域网下可按需与电脑双向增量同步，冲突时自动保留双方版本不覆盖。
        </p>

        {pairing ? (
          <div className="space-y-2.5 pt-1">
            <div className="p-2.5 rounded-xl bg-surface text-[11px] text-ink-muted space-y-1">
              <div>已绑定电脑：{pairing.serverUrl}</div>
              <div>本机标识：{getOrCreateDeviceId()}</div>
              <div>上次同步：{pairing.lastSyncAt ? pairing.lastSyncAt.slice(0, 19).replace("T", " ") : "尚未执行首次同步"}</div>
              {typeof stats?.pending_sync === "number" && stats.pending_sync > 0 && (
                <div className="text-autumn font-medium">待上传离线变更：{stats.pending_sync} 条</div>
              )}
            </div>
            {lastSyncNote && (
              <div className="p-2.5 rounded-xl bg-accent-soft/70 text-xs text-accent leading-relaxed">{lastSyncNote}</div>
            )}
            <div className="flex gap-2">
              <Button variant="primary" size="sm" onClick={handleSyncNow} disabled={syncing} className="flex-1" data-testid="mobile-sync-now">
                {syncing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                {syncing ? "同步中..." : "立即双向同步"}
              </Button>
              <Button variant="secondary" size="sm" onClick={handleUnpair}>
                <Unlink className="w-3.5 h-3.5" />
                解绑
              </Button>
            </div>
          </div>
        ) : showPairForm ? (
          <div className="space-y-2.5 pt-1">
            <Input
              value={serverUrl}
              onChange={(e) => setServerUrl(e.target.value)}
              placeholder="电脑局域网地址，如 http://192.168.1.100:8000"
              data-testid="pair-server-url"
            />
            <Input
              value={pairCode}
              onChange={(e) => setPairCode(e.target.value)}
              placeholder="输入电脑端一次性配对码（或粘贴二维码内容）"
              data-testid="pair-code-input"
            />
            <Input
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="本设备名称（如：我的安卓手机）"
            />
            <div className="flex gap-2">
              <Button variant="primary" size="sm" onClick={handlePairSubmit} disabled={pairingBusy} className="flex-1" data-testid="pair-confirm-btn">
                {pairingBusy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                确认配对
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setShowPairForm(false)}>
                取消
              </Button>
            </div>
          </div>
        ) : (
          <Button variant="secondary" size="sm" onClick={() => setShowPairForm(true)} data-testid="open-pair-form-btn">
            <Link2 className="w-3.5 h-3.5 text-accent" />
            配对我的电脑端（可选）
          </Button>
        )}
      </Card>

      {/* Quick Navigation List */}
      <Card className="divide-y divide-border overflow-hidden">
        {[
          { icon: Cpu, label: "模型与运行模式", desc: "配置自己的 API Key、切换轻量/本地模式", page: "models" as const },
          { icon: Database, label: "数据导入与管理", desc: "ChatGPT 导出导入、完整性校验与备份", page: "data" as const },
          { icon: Heart, label: "我的收藏夹", desc: "珍藏的记忆片段与历史对话", page: "favorites" as const },
          { icon: Settings, label: "AI 伙伴与隐私设置", desc: "昵称、梧桐叶头像、交流风格与外观主题", page: "settings" as const },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.page}
              onClick={() => setActivePage(item.page)}
              className="w-full px-4 py-3.5 flex items-center gap-3 text-left hover:bg-surface/70 transition-colors"
            >
              <div className="w-8 h-8 rounded-xl bg-accent-soft/70 text-accent flex items-center justify-center shrink-0">
                <Icon className="w-4 h-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium text-ink">{item.label}</div>
                <div className="text-[11px] text-ink-muted truncate">{item.desc}</div>
              </div>
              <ChevronRight className="w-4 h-4 text-ink-subtle shrink-0" />
            </button>
          );
        })}
      </Card>

      {/* Quick Open JSON Backup on Mobile */}
      <div className="flex items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-1.5 text-[11px] text-ink-muted">
          <Shield className="w-3.5 h-3.5 text-accent" />
          <span>私人记忆默认留在本机，绝不上传开发者服务器</span>
        </div>
        {engineMode === "standalone-local" && (
          <Button variant="ghost" size="sm" onClick={handleLocalExport}>
            <Download className="w-3.5 h-3.5" />
            导出 JSON
          </Button>
        )}
      </div>

      <div className="text-center text-[11px] text-ink-subtle pt-2 flex items-center justify-center gap-1.5">
        <Smartphone className="w-3 h-3" />
        <span>拾忆 MemoryOS · v0.1.0 Beta · 设备 {getOrCreateDeviceId()}</span>
      </div>
    </div>
  );
}
