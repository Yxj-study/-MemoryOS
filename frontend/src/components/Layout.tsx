import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  BookOpen,
  Clock,
  Cpu,
  Database,
  HeartHandshake,
  History,
  Home,
  MessageSquare,
  Moon,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  Sun,
  X,
  Pin,
  Shield,
  Sparkles,
} from "lucide-react";
import { apiFetch, type AppSettings, type MemoryItem } from "@/lib/api";
import { cn, formatDate, MEMORY_TYPE_LABELS, PRIVACY_LABELS } from "@/lib/utils";
import { useAppStore, type NavPage } from "@/store/useAppStore";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { ShiyiLogo } from "@/components/BrandArt";

const PRIMARY_NAV: Array<{ id: NavPage; label: string; icon: React.ComponentType<{ className?: string }>; shortcut: string }> = [
  { id: "home", label: "首页", icon: Home, shortcut: "1" },
  { id: "chat", label: "开始对话", icon: MessageSquare, shortcut: "2" },
  { id: "memories", label: "我的记忆", icon: BookOpen, shortcut: "3" },
  { id: "timeline", label: "人生时间轴", icon: Clock, shortcut: "4" },
  { id: "pastself", label: "往日的我", icon: History, shortcut: "5" },
  { id: "shared", label: "共同记忆", icon: HeartHandshake, shortcut: "6" },
  { id: "graph", label: "记忆星图", icon: Network, shortcut: "7" },
  { id: "favorites", label: "收藏夹", icon: Bookmark, shortcut: "8" },
];

const BOTTOM_NAV: Array<{ id: NavPage; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "data", label: "数据管理", icon: Database },
  { id: "models", label: "模型设置", icon: Cpu },
  { id: "settings", label: "系统设置", icon: Settings },
];

export function Sidebar({ settings }: { settings?: AppSettings }) {
  const { activePage, setActivePage, sidebarCollapsed, toggleSidebar, theme, setTheme, setCommandOpen } = useAppStore();
  const qc = useQueryClient();

  const handleToggleTheme = async () => {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    try {
      await apiFetch("/api/v1/settings", { method: "PATCH", body: JSON.stringify({ theme: next }) });
      qc.invalidateQueries({ queryKey: ["settings"] });
    } catch {
      // ignore offline
    }
  };

  const displayName = settings?.user_profile?.display_name || "个人记忆空间";
  const avatarText = settings?.user_profile?.avatar_text || (displayName ? displayName[0] : "拾");

  return (
    <aside
      className={cn(
        "h-screen bg-surface border-r border-border flex flex-col justify-between transition-all duration-200 shrink-0 select-none",
        sidebarCollapsed ? "w-[68px]" : "w-[244px]"
      )}
    >
      <div className="p-3 flex flex-col gap-1 overflow-y-auto">
        {/* Brand Header */}
        <div className="flex items-center justify-between px-2 py-2 mb-2">
          <button
            onClick={() => setActivePage("home")}
            className="flex items-center gap-2.5 text-left min-w-0"
          >
            <ShiyiLogo size={32} className="shadow-card rounded-[10px]" />
            {!sidebarCollapsed && (
              <div className="truncate">
                <div className="text-sm font-semibold text-ink tracking-wide leading-tight">拾忆</div>
                <div className="text-[11px] text-ink-subtle leading-tight">MemoryOS</div>
              </div>
            )}
          </button>
          <button
            onClick={toggleSidebar}
            title={sidebarCollapsed ? "展开导航栏" : "折叠导航栏"}
            className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-card transition-colors"
          >
            {sidebarCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>
        </div>

        {/* Quick Search Trigger */}
        <button
          onClick={() => setCommandOpen(true)}
          className={cn(
            "flex items-center gap-2.5 px-2.5 h-9 rounded-xl bg-card border border-border text-ink-muted hover:text-ink hover:border-accent/40 transition-colors mb-2",
            sidebarCollapsed && "justify-center px-0"
          )}
          title="快捷搜索记忆 (Ctrl+K)"
        >
          <Search className="w-4 h-4 shrink-0" />
          {!sidebarCollapsed && (
            <>
              <span className="text-xs flex-1 text-left">搜索记忆...</span>
              <kbd className="text-[10px] px-1.5 py-0.5 rounded bg-surface border border-border text-ink-subtle">
                Ctrl K
              </kbd>
            </>
          )}
        </button>

        {/* Primary Navigation */}
        <nav className="flex flex-col gap-0.5" aria-label="主导航">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                data-testid={`nav-${item.id}`}
                onClick={() => setActivePage(item.id)}
                title={sidebarCollapsed ? item.label : undefined}
                className={cn(
                  "flex items-center gap-2.5 px-2.5 h-9 rounded-xl text-[13.5px] transition-all",
                  sidebarCollapsed && "justify-center px-0",
                  active
                    ? "bg-card text-accent font-medium shadow-card border border-border/80"
                    : "text-ink-muted hover:text-ink hover:bg-card/60"
                )}
              >
                <Icon className={cn("w-4 h-4 shrink-0", active && "text-accent")} />
                {!sidebarCollapsed && <span className="truncate flex-1 text-left">{item.label}</span>}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Fixed Section */}
      <div className="p-3 border-t border-border flex flex-col gap-0.5">
        {BOTTOM_NAV.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              data-testid={`nav-${item.id}`}
              onClick={() => setActivePage(item.id)}
              title={sidebarCollapsed ? item.label : undefined}
              className={cn(
                "flex items-center gap-2.5 px-2.5 h-9 rounded-xl text-[13.5px] transition-all",
                sidebarCollapsed && "justify-center px-0",
                active
                  ? "bg-card text-accent font-medium shadow-card border border-border/80"
                  : "text-ink-muted hover:text-ink hover:bg-card/60"
              )}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {!sidebarCollapsed && <span className="truncate flex-1 text-left">{item.label}</span>}
            </button>
          );
        })}

        {/* Profile & Theme row */}
        <div
          className={cn(
            "mt-2 pt-2 border-t border-border/70 flex items-center gap-2 px-1.5",
            sidebarCollapsed && "flex-col px-0"
          )}
        >
          <button
            onClick={() => setActivePage("settings")}
            className="flex items-center gap-2.5 flex-1 min-w-0 text-left hover:opacity-85 transition-opacity"
            title="个人资料与设置"
          >
            <div className="w-7 h-7 rounded-full bg-warm-soft text-warm border border-warm/25 flex items-center justify-center text-xs font-semibold shrink-0">
              {avatarText}
            </div>
            {!sidebarCollapsed && (
              <div className="truncate">
                <div className="text-xs font-medium text-ink truncate">{displayName}</div>
                <div className="text-[10px] text-ink-subtle">本地优先 · 隐私受控</div>
              </div>
            )}
          </button>
          <button
            onClick={handleToggleTheme}
            title={theme === "light" ? "切换深色模式" : "切换浅色模式"}
            data-testid="theme-toggle"
            className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-card transition-colors"
          >
            {theme === "light" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </aside>
  );
}

export function RightDetailDrawer() {
  const { rightDrawer, closeDrawer, openDrawer } = useAppStore();

  const { data: memDetail, isLoading } = useQuery({
    queryKey: ["memory-detail", rightDrawer?.memoryId],
    queryFn: () =>
      apiFetch<{
        memory: MemoryItem;
        versions: MemoryItem[];
        linked_memories: MemoryItem[];
        source_message?: { content: string; timestamp: string; role: string } | null;
      }>(`/api/v1/memories/${rightDrawer?.memoryId}`),
    enabled: Boolean(rightDrawer?.kind === "memory" && rightDrawer?.memoryId),
  });

  const { data: allMemories } = useQuery({
    queryKey: ["memories-all-drawer"],
    queryFn: () => apiFetch<MemoryItem[]>("/api/v1/memories?limit=200"),
    enabled: Boolean(rightDrawer?.kind === "graph-node"),
  });

  if (!rightDrawer) return null;

  const relatedGraphMems =
    rightDrawer.kind === "graph-node" && allMemories && rightDrawer.memoryIds
      ? allMemories.filter((m) => rightDrawer.memoryIds?.includes(m.memory_id))
      : [];

  return (
    <aside className="fixed md:static inset-y-0 right-0 z-40 w-[90vw] max-w-[360px] h-screen bg-surface border-l border-border flex flex-col shrink-0 shadow-soft md:shadow-none">
      <div className="h-13 px-4 py-3.5 border-b border-border flex items-center justify-between">
        <span className="text-sm font-semibold text-ink">
          {rightDrawer.kind === "memory" ? "记忆溯源与版本详情" : "星图节点详情"}
        </span>
        <button
          onClick={closeDrawer}
          data-testid="close-detail-drawer"
          className="p-1 rounded-lg text-ink-muted hover:text-ink hover:bg-card"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {rightDrawer.kind === "memory" && (
          <>
            {isLoading && <div className="text-xs text-ink-muted">正在加载记忆详情...</div>}
            {memDetail && (
              <>
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone="accent">
                      {MEMORY_TYPE_LABELS[memDetail.memory.memory_type] || memDetail.memory.memory_type}
                    </Badge>
                    <Badge tone={memDetail.memory.privacy_level === "highly_sensitive" ? "danger" : "neutral"}>
                      <Shield className="w-3 h-3" />
                      {PRIVACY_LABELS[memDetail.memory.privacy_level]}
                    </Badge>
                    {memDetail.memory.pinned && (
                      <Badge tone="warm">
                        <Pin className="w-3 h-3" />
                        已置顶
                      </Badge>
                    )}
                    {memDetail.memory.subject_scope && memDetail.memory.subject_scope !== "self" && (
                      <Badge tone="warm">
                        {memDetail.memory.subject_scope === "other" ? "他人信息" : "外部引用"}
                      </Badge>
                    )}
                  </div>
                  <Card className="p-4">
                    <p className="text-sm text-ink leading-relaxed whitespace-pre-wrap">{memDetail.memory.content}</p>
                    {memDetail.memory.extraction_reason && (
                      <div className="mt-3 px-3 py-2 rounded-xl bg-accent-soft/70 text-[11px] text-accent leading-relaxed">
                        <strong>为什么记住了这条信息：</strong>{memDetail.memory.extraction_reason}
                      </div>
                    )}
                    <div className="mt-3 pt-2.5 border-t border-border text-[11px] text-ink-subtle space-y-1">
                      <div>归属范围：{memDetail.memory.subject_scope === "other" ? "他人信息" : memDetail.memory.subject_scope === "quoted" ? "外部引用" : "用户本人"}</div>
                      <div>来源类型：{memDetail.memory.origin_kind === "model_inferred" ? "AI 推断" : "用户明确陈述"}</div>
                      <div>发生时间：{formatDate(memDetail.memory.event_time)}</div>
                      <div>认知时间：{formatDate(memDetail.memory.known_at)}</div>
                      <div>编号：{memDetail.memory.memory_id} · 版本 v{memDetail.memory.version}</div>
                    </div>
                  </Card>
                </div>

                {memDetail.source_message && (
                  <div className="space-y-1.5">
                    <div className="text-xs font-medium text-ink-muted">原始对话出处</div>
                    <Card className="p-3.5 bg-canvas">
                      <p className="text-xs text-ink leading-relaxed">{memDetail.source_message.content}</p>
                      <div className="text-[10px] text-ink-subtle mt-2">
                        记录于 {formatDate(memDetail.source_message.timestamp)}
                      </div>
                    </Card>
                  </div>
                )}

                {memDetail.memory.related_entities.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-xs font-medium text-ink-muted">关联人物与主题</div>
                    <div className="flex flex-wrap gap-1.5">
                      {memDetail.memory.related_entities.map((e) => (
                        <Badge key={e}>{e}</Badge>
                      ))}
                    </div>
                  </div>
                )}

                {memDetail.linked_memories.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-xs font-medium text-ink-muted">关联记忆</div>
                    <div className="space-y-2">
                      {memDetail.linked_memories.map((lm) => (
                        <button
                          key={lm.memory_id}
                          onClick={() => openDrawer({ kind: "memory", memoryId: lm.memory_id })}
                          className="w-full text-left p-3 rounded-xl bg-card border border-border hover:border-accent/40 transition-colors"
                        >
                          <div className="text-xs text-ink line-clamp-2">{lm.content}</div>
                          <div className="text-[10px] text-ink-subtle mt-1">{formatDate(lm.event_time)}</div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <div className="space-y-1.5">
                  <div className="text-xs font-medium text-ink-muted">
                    历史版本链（{memDetail.versions.length}）
                  </div>
                  <div className="space-y-2">
                    {memDetail.versions.map((v) => (
                      <Card key={v.memory_id} className="p-3">
                        <div className="flex items-center justify-between text-[11px] text-ink-subtle mb-1">
                          <span>v{v.version} · {v.status === "active" ? "当前生效" : "历史归档"}</span>
                          <span>{formatDate(v.event_time)}</span>
                        </div>
                        <p className="text-xs text-ink leading-relaxed">{v.content}</p>
                      </Card>
                    ))}
                  </div>
                </div>
              </>
            )}
          </>
        )}

        {rightDrawer.kind === "graph-node" && (
          <div className="space-y-3">
            <Card className="p-4">
              <div className="flex items-center justify-between mb-1.5">
                <h4 className="text-sm font-semibold text-ink">{rightDrawer.title}</h4>
                {rightDrawer.category && <Badge tone="accent">{rightDrawer.category}</Badge>}
              </div>
              {rightDrawer.detail && (
                <p className="text-xs text-ink-muted leading-relaxed">{rightDrawer.detail}</p>
              )}
            </Card>
            <div className="text-xs font-medium text-ink-muted">
              关联记忆（{relatedGraphMems.length}）
            </div>
            <div className="space-y-2">
              {relatedGraphMems.map((m) => (
                <button
                  key={m.memory_id}
                  onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                  className="w-full text-left p-3 rounded-xl bg-card border border-border hover:border-accent/40 transition-colors"
                >
                  <div className="text-xs text-ink leading-relaxed line-clamp-3">{m.content}</div>
                  <div className="text-[10px] text-ink-subtle mt-1.5 flex items-center gap-2">
                    <span>{formatDate(m.event_time)}</span>
                    <span>{MEMORY_TYPE_LABELS[m.memory_type] || m.memory_type}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

export function CommandPalette() {
  const { commandOpen, setCommandOpen, setActivePage, openDrawer } = useAppStore();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Array<{ memory: MemoryItem; score: number }>>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen(!commandOpen);
      } else if (e.key === "Escape" && commandOpen) {
        setCommandOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [commandOpen, setCommandOpen]);

  useEffect(() => {
    if (!commandOpen || !query.trim()) {
      setHits([]);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await apiFetch<{ results: Array<{ memory: MemoryItem; score: number }> }>(
          "/api/v1/memories/search",
          { method: "POST", body: JSON.stringify({ query: query.trim(), top_k: 6 }) }
        );
        setHits(res.results || []);
      } catch {
        setHits([]);
      } finally {
        setSearching(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [query, commandOpen]);

  if (!commandOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/35 flex items-start justify-center pt-[14vh] px-4"
      onClick={() => setCommandOpen(false)}
    >
      <Card
        className="w-full max-w-xl overflow-hidden shadow-soft"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-border">
          <Search className="w-4 h-4 text-ink-muted" />
          <Input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索历史记忆、愿望、人物，或快速跳转页面..."
            className="border-none bg-transparent px-0 h-7 focus:outline-none"
          />
          <Button variant="ghost" size="icon" onClick={() => setCommandOpen(false)}>
            <X className="w-4 h-4" />
          </Button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2 space-y-1">
          {!query.trim() && (
            <div className="p-2">
              <div className="text-[11px] font-medium text-ink-subtle px-2 mb-1.5">快速前往</div>
              <div className="grid grid-cols-2 gap-1">
                {PRIMARY_NAV.map((n) => (
                  <button
                    key={n.id}
                    onClick={() => {
                      setActivePage(n.id);
                      setCommandOpen(false);
                    }}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-xl text-xs text-ink hover:bg-surface transition-colors text-left"
                  >
                    <n.icon className="w-3.5 h-3.5 text-ink-muted" />
                    <span>{n.label}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {searching && <div className="p-4 text-center text-xs text-ink-muted">正在混合检索记忆...</div>}

          {!searching && query.trim() && hits.length === 0 && (
            <div className="p-6 text-center text-xs text-ink-muted">
              未检索到与“{query}”相关的记忆记录。
            </div>
          )}

          {hits.map((h) => (
            <button
              key={h.memory.memory_id}
              onClick={() => {
                openDrawer({ kind: "memory", memoryId: h.memory.memory_id });
                setCommandOpen(false);
              }}
              className="w-full text-left px-3 py-2.5 rounded-xl hover:bg-surface transition-colors flex items-start gap-2.5"
            >
              <Sparkles className="w-3.5 h-3.5 text-accent mt-0.5 shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="text-xs text-ink line-clamp-2">{h.memory.content}</div>
                <div className="text-[10px] text-ink-subtle mt-1">
                  {formatDate(h.memory.event_time)} · {MEMORY_TYPE_LABELS[h.memory.memory_type]}
                </div>
              </div>
            </button>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function ToastBar() {
  const { toast, clearToast } = useAppStore();
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(clearToast, 3600);
    return () => clearTimeout(t);
  }, [toast, clearToast]);

  if (!toast) return null;
  return (
    <div className="fixed bottom-20 md:bottom-5 right-4 md:right-5 z-50">
      <Card
        className={cn(
          "px-4 py-2.5 text-xs font-medium shadow-soft flex items-center gap-2.5",
          toast.tone === "error" && "border-danger/40 text-danger",
          toast.tone === "ok" && "border-accent/40 text-accent"
        )}
      >
        <span>{toast.message}</span>
        <button onClick={clearToast} className="opacity-60 hover:opacity-100">
          <X className="w-3.5 h-3.5" />
        </button>
      </Card>
    </div>
  );
}
