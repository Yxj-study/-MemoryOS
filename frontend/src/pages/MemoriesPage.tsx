import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  BookmarkCheck,
  Clock,
  Edit3,
  GitMerge,
  LayoutGrid,
  List,
  Pin,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { apiFetch, type MemoryItem } from "@/lib/api";
import { formatDate, MEMORY_TYPE_LABELS, PRIVACY_LABELS } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, EmptyState, Input, Select, Textarea } from "@/components/ui/primitives";
import { ConfirmDialog } from "@/components/ConfirmDialog";

export function MemoriesPage() {
  const { openDrawer, showToast } = useAppStore();
  const qc = useQueryClient();

  const [viewMode, setViewMode] = useState<"card" | "list" | "timeline">("card");
  const [searchQ, setSearchQ] = useState("");
  const [searchHits, setSearchHits] = useState<MemoryItem[] | null>(null);
  const [filterType, setFilterType] = useState("");
  const [filterPrivacy, setFilterPrivacy] = useState("");
  const [filterYear, setFilterYear] = useState("");
  const [filterEntity, setFilterEntity] = useState("");
  const [filterTag, setFilterTag] = useState("");
  const [minImp, setMinImp] = useState("0");

  // Create / Correct / Merge / Delete modals
  const [showCreate, setShowCreate] = useState(false);
  const [newContent, setNewContent] = useState("");
  const [newSummary, setNewSummary] = useState("");
  const [newType, setNewType] = useState("episodic");
  const [newPrivacy, setNewPrivacy] = useState("private");
  const [newDate, setNewDate] = useState("");
  const [newEntities, setNewEntities] = useState("");
  const [newTags, setNewTags] = useState("");

  const [correctTarget, setCorrectTarget] = useState<MemoryItem | null>(null);
  const [correctContent, setCorrectContent] = useState("");

  const [selectedForMerge, setSelectedForMerge] = useState<string[]>([]);
  const [showMerge, setShowMerge] = useState(false);
  const [mergeContent, setMergeContent] = useState("");

  const [deleteTarget, setDeleteTarget] = useState<MemoryItem | null>(null);

  const queryParams = new URLSearchParams();
  if (filterType) queryParams.set("memory_type", filterType);
  if (filterPrivacy) queryParams.set("privacy_level", filterPrivacy);
  if (filterYear) queryParams.set("year", filterYear);
  if (filterEntity.trim()) queryParams.set("entity", filterEntity.trim());
  if (filterTag.trim()) queryParams.set("tag", filterTag.trim());
  if (Number(minImp) > 0) queryParams.set("min_importance", minImp);

  const { data: memories = [], isLoading } = useQuery({
    queryKey: ["memories", queryParams.toString()],
    queryFn: () => apiFetch<MemoryItem[]>(`/api/v1/memories?${queryParams.toString()}`),
  });

  const displayed = searchHits ?? memories;

  const groupedByMonth = useMemo(() => {
    const map: Record<string, MemoryItem[]> = {};
    for (const m of displayed) {
      const ym = m.event_time.slice(0, 7);
      (map[ym] ||= []).push(m);
    }
    return Object.entries(map).sort((a, b) => b[0].localeCompare(a[0]));
  }, [displayed]);

  const handleHybridSearch = async () => {
    if (!searchQ.trim()) {
      setSearchHits(null);
      return;
    }
    try {
      const res = await apiFetch<{ results: Array<{ memory: MemoryItem }> }>("/api/v1/memories/search", {
        method: "POST",
        body: JSON.stringify({
          query: searchQ.trim(),
          top_k: 30,
          memory_types: filterType ? [filterType] : null,
          privacy_levels: filterPrivacy ? [filterPrivacy] : null,
        }),
      });
      setSearchHits(res.results.map((r) => r.memory));
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleCreate = async () => {
    if (!newContent.trim()) return;
    try {
      await apiFetch("/api/v1/memories", {
        method: "POST",
        body: JSON.stringify({
          content: newContent.trim(),
          summary: newSummary.trim() || newContent.trim().slice(0, 60),
          memory_type: newType,
          privacy_level: newPrivacy,
          event_time: newDate ? new Date(newDate).toISOString() : null,
          related_entities: newEntities.split(/[,，\s]+/).filter(Boolean),
          tags: newTags.split(/[,，\s]+/).filter(Boolean),
        }),
      });
      setShowCreate(false);
      setNewContent("");
      setNewSummary("");
      setNewEntities("");
      setNewTags("");
      await qc.invalidateQueries({ queryKey: ["memories"] });
      await qc.invalidateQueries({ queryKey: ["home-summary"] });
      showToast("新记忆已写入账本", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleCorrect = async () => {
    if (!correctTarget || !correctContent.trim()) return;
    try {
      await apiFetch(`/api/v1/memories/${correctTarget.memory_id}/correct`, {
        method: "POST",
        body: JSON.stringify({ new_content: correctContent.trim() }),
      });
      setCorrectTarget(null);
      await qc.invalidateQueries({ queryKey: ["memories"] });
      showToast("已生成修订新版本，原历史版本完整保留", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleMerge = async () => {
    if (selectedForMerge.length < 2 || !mergeContent.trim()) return;
    try {
      await apiFetch("/api/v1/memories/merge", {
        method: "POST",
        body: JSON.stringify({
          memory_ids: selectedForMerge,
          merged_content: mergeContent.trim(),
        }),
      });
      setSelectedForMerge([]);
      setShowMerge(false);
      setMergeContent("");
      await qc.invalidateQueries({ queryKey: ["memories"] });
      showToast("已合并为新记忆并保留原始来源链", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handlePin = async (m: MemoryItem) => {
    await apiFetch(`/api/v1/memories/${m.memory_id}/pin`, {
      method: "POST",
      body: JSON.stringify({ pinned: !m.pinned }),
    });
    qc.invalidateQueries({ queryKey: ["memories"] });
  };

  const handleFavorite = async (m: MemoryItem) => {
    await apiFetch(`/api/v1/memories/${m.memory_id}/favorite`, {
      method: "POST",
      body: JSON.stringify({ favorited: !m.favorited }),
    });
    qc.invalidateQueries({ queryKey: ["memories"] });
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    await apiFetch(`/api/v1/memories/${deleteTarget.memory_id}`, { method: "DELETE" });
    setDeleteTarget(null);
    await qc.invalidateQueries({ queryKey: ["memories"] });
    await qc.invalidateQueries({ queryKey: ["home-summary"] });
    showToast("已永久删除该记忆并同步重建向量索引", "ok");
  };

  const toggleSelectMerge = (id: string) => {
    setSelectedForMerge((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="max-w-6xl mx-auto px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-serif font-semibold text-ink">我的记忆</h1>
          <p className="text-xs text-ink-muted mt-1">
            支持卡片、列表与时间线三种视图；支持置顶豁免遗忘、非破坏性纠错与多条合并。
          </p>
        </div>
        <div className="flex items-center gap-2">
          {selectedForMerge.length >= 2 && (
            <Button
              variant="warm"
              size="sm"
              onClick={() => {
                const chosen = displayed.filter((m) => selectedForMerge.includes(m.memory_id));
                setMergeContent(chosen.map((m) => m.content).join("\n"));
                setShowMerge(true);
              }}
            >
              <GitMerge className="w-3.5 h-3.5" />
              合并已选 ({selectedForMerge.length})
            </Button>
          )}
          <Button variant="primary" size="sm" onClick={() => setShowCreate(true)} data-testid="add-memory-btn">
            <Plus className="w-4 h-4" />
            新增记忆
          </Button>
        </div>
      </div>

      {/* Search & Multi-Facet Filter Bar */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-4 h-4 text-ink-subtle absolute left-3 top-2.5" />
            <Input
              value={searchQ}
              onChange={(e) => {
                setSearchQ(e.target.value);
                if (!e.target.value.trim()) setSearchHits(null);
              }}
              onKeyDown={(e) => e.key === "Enter" && handleHybridSearch()}
              placeholder="混合检索记忆内容、年份或人物..."
              className="pl-9"
              data-testid="memory-search-input"
            />
          </div>
          <Button variant="primary" size="sm" onClick={handleHybridSearch}>
            检索
          </Button>
          {searchHits && (
            <Button variant="ghost" size="sm" onClick={() => { setSearchQ(""); setSearchHits(null); }}>
              清除检索
            </Button>
          )}

          {/* View Mode Switcher */}
          <div className="flex items-center rounded-xl border border-border p-0.5 bg-surface ml-auto">
            {[
              { id: "card", icon: LayoutGrid, title: "卡片视图" },
              { id: "list", icon: List, title: "列表视图" },
              { id: "timeline", icon: Clock, title: "时间线视图" },
            ].map((v) => (
              <button
                key={v.id}
                title={v.title}
                onClick={() => setViewMode(v.id as typeof viewMode)}
                className={`p-1.5 rounded-lg transition-colors ${
                  viewMode === v.id ? "bg-card text-accent shadow-card" : "text-ink-muted hover:text-ink"
                }`}
              >
                <v.icon className="w-3.5 h-3.5" />
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select value={filterType} onChange={(e) => setFilterType(e.target.value)} className="h-8 text-xs">
            <option value="">全部类型</option>
            {Object.entries(MEMORY_TYPE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </Select>
          <Select value={filterPrivacy} onChange={(e) => setFilterPrivacy(e.target.value)} className="h-8 text-xs">
            <option value="">全部隐私等级</option>
            <option value="public">公开</option>
            <option value="private">私人</option>
            <option value="highly_sensitive">高度敏感</option>
          </Select>
          <Input
            value={filterYear}
            onChange={(e) => setFilterYear(e.target.value)}
            placeholder="年份(如2026)"
            className="h-8 text-xs w-28"
          />
          <Input
            value={filterEntity}
            onChange={(e) => setFilterEntity(e.target.value)}
            placeholder="人物/实体"
            className="h-8 text-xs w-28"
          />
          <Input
            value={filterTag}
            onChange={(e) => setFilterTag(e.target.value)}
            placeholder="标签"
            className="h-8 text-xs w-24"
          />
          <Select value={minImp} onChange={(e) => setMinImp(e.target.value)} className="h-8 text-xs">
            <option value="0">全部重要度</option>
            <option value="0.7">较重要 (≥0.7)</option>
            <option value="0.85">核心重要 (≥0.85)</option>
          </Select>
        </div>
      </Card>

      {/* Memory Views */}
      {isLoading ? (
        <div className="text-center text-xs text-ink-muted py-12">正在加载记忆...</div>
      ) : displayed.length === 0 ? (
        <EmptyState
          icon={<Search className="w-5 h-5" />}
          title="没有符合条件的记忆"
          description="点击右上角「新增记忆」记录一件事，或在「数据管理」中导入历史对话。"
          action={
            <Button variant="primary" size="sm" onClick={() => setShowCreate(true)}>
              记录第一条记忆
            </Button>
          }
        />
      ) : viewMode === "card" ? (
        <div className="grid md:grid-cols-2 gap-4">
          {displayed.map((m) => (
            <Card key={m.memory_id} className="p-4 flex flex-col justify-between gap-3 hover:border-accent/40 transition-colors">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <input
                      type="checkbox"
                      checked={selectedForMerge.includes(m.memory_id)}
                      onChange={() => toggleSelectMerge(m.memory_id)}
                      title="勾选以合并记忆"
                    />
                    <Badge tone="accent">{MEMORY_TYPE_LABELS[m.memory_type] || m.memory_type}</Badge>
                    <Badge tone={m.privacy_level === "highly_sensitive" ? "danger" : "neutral"}>
                      {PRIVACY_LABELS[m.privacy_level]}
                    </Badge>
                    {m.pinned && <Badge tone="warm">置顶</Badge>}
                  </div>
                  <span className="text-[11px] text-ink-subtle">{formatDate(m.event_time)}</span>
                </div>

                <button
                  onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                  className="text-left block w-full"
                >
                  <div className="text-sm font-medium text-ink mb-1 line-clamp-1">{m.summary || m.content.slice(0, 36)}</div>
                  <p className="text-xs text-ink-muted leading-relaxed line-clamp-3">{m.content}</p>
                </button>
              </div>

              <div className="flex items-center justify-between pt-2.5 border-t border-border/60 text-[11px] text-ink-subtle">
                <div className="flex items-center gap-1.5 truncate">
                  <span>v{m.version}</span>
                  {m.related_entities.slice(0, 2).map((e) => (
                    <span key={e} className="px-1.5 py-0.5 rounded bg-surface text-ink-muted">{e}</span>
                  ))}
                </div>
                <div className="flex items-center gap-1">
                  <button onClick={() => handlePin(m)} title="置顶/取消置顶" className={`p-1 rounded hover:bg-surface ${m.pinned ? "text-warm" : ""}`}>
                    <Pin className="w-3.5 h-3.5" />
                  </button>
                  <button onClick={() => handleFavorite(m)} title="收藏" className={`p-1 rounded hover:bg-surface ${m.favorited ? "text-warm" : ""}`}>
                    {m.favorited ? <BookmarkCheck className="w-3.5 h-3.5" /> : <Bookmark className="w-3.5 h-3.5" />}
                  </button>
                  <button
                    onClick={() => {
                      setCorrectTarget(m);
                      setCorrectContent(m.content);
                    }}
                    title="纠错并保留历史版本"
                    className="p-1 rounded hover:bg-surface hover:text-ink"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>
                  <button onClick={() => setDeleteTarget(m)} title="永久删除" className="p-1 rounded hover:bg-surface hover:text-danger">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : viewMode === "list" ? (
        <Card className="divide-y divide-border">
          {displayed.map((m) => (
            <div key={m.memory_id} className="p-4 flex items-center gap-3 hover:bg-surface/40 transition-colors">
              <input
                type="checkbox"
                checked={selectedForMerge.includes(m.memory_id)}
                onChange={() => toggleSelectMerge(m.memory_id)}
              />
              <span className="text-xs text-ink-subtle w-24 shrink-0">{formatDate(m.event_time)}</span>
              <Badge tone="accent" className="shrink-0">{MEMORY_TYPE_LABELS[m.memory_type]}</Badge>
              <button
                onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                className="flex-1 text-left text-sm text-ink truncate hover:text-accent"
              >
                {m.content}
              </button>
              <div className="flex items-center gap-1 shrink-0">
                <button onClick={() => handlePin(m)} className={`p-1 ${m.pinned ? "text-warm" : "text-ink-subtle"}`}>
                  <Pin className="w-3.5 h-3.5" />
                </button>
                <button onClick={() => { setCorrectTarget(m); setCorrectContent(m.content); }} className="p-1 text-ink-subtle hover:text-ink">
                  <Edit3 className="w-3.5 h-3.5" />
                </button>
                <button onClick={() => setDeleteTarget(m)} className="p-1 text-ink-subtle hover:text-danger">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </Card>
      ) : (
        <div className="space-y-6">
          {groupedByMonth.map(([ym, list]) => (
            <div key={ym} className="space-y-2.5">
              <h3 className="text-sm font-serif font-semibold text-warm">{ym}</h3>
              <div className="border-l-2 border-border pl-4 space-y-2.5">
                {list.map((m) => (
                  <Card
                    key={m.memory_id}
                    className="p-3.5 cursor-pointer hover:border-accent/40"
                    onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                  >
                    <div className="flex items-center gap-2 text-[11px] text-ink-subtle mb-1">
                      <span>{formatDate(m.event_time)}</span>
                      <Badge tone="accent">{MEMORY_TYPE_LABELS[m.memory_type]}</Badge>
                    </div>
                    <p className="text-sm text-ink leading-relaxed">{m.content}</p>
                  </Card>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create Memory Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <Card className="w-full max-w-lg p-6 space-y-4 shadow-soft">
            <h3 className="text-base font-semibold text-ink">新增一条长期记忆</h3>
            <div className="space-y-3">
              <Input value={newSummary} onChange={(e) => setNewSummary(e.target.value)} placeholder="简短标题 / 摘要（可选）" />
              <Textarea rows={4} value={newContent} onChange={(e) => setNewContent(e.target.value)} placeholder="写下真实经历、想法或愿望..." data-testid="create-mem-content" />
              <div className="grid grid-cols-3 gap-2">
                <Select value={newType} onChange={(e) => setNewType(e.target.value)}>
                  {Object.entries(MEMORY_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </Select>
                <Select value={newPrivacy} onChange={(e) => setNewPrivacy(e.target.value)}>
                  <option value="private">私人（本地）</option>
                  <option value="public">公开</option>
                  <option value="highly_sensitive">高度敏感</option>
                </Select>
                <Input type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Input value={newEntities} onChange={(e) => setNewEntities(e.target.value)} placeholder="关联人物/主题（逗号分隔）" />
                <Input value={newTags} onChange={(e) => setNewTags(e.target.value)} placeholder="标签（逗号分隔）" />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowCreate(false)}>取消</Button>
              <Button variant="primary" onClick={handleCreate} data-testid="create-mem-submit">保存记忆</Button>
            </div>
          </Card>
        </div>
      )}

      {/* Correct Memory Modal */}
      {correctTarget && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <Card className="w-full max-w-lg p-6 space-y-4 shadow-soft">
            <h3 className="text-base font-semibold text-ink">纠错与修订（非破坏性版本链）</h3>
            <p className="text-xs text-ink-muted">修订后会生成新版本，原有历史版本仍会保留在版本记录与「往日的我」时间视角中。</p>
            <Textarea rows={4} value={correctContent} onChange={(e) => setCorrectContent(e.target.value)} />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setCorrectTarget(null)}>取消</Button>
              <Button variant="primary" onClick={handleCorrect}>保存修订版本</Button>
            </div>
          </Card>
        </div>
      )}

      {/* Merge Memories Modal */}
      {showMerge && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <Card className="w-full max-w-lg p-6 space-y-4 shadow-soft">
            <h3 className="text-base font-semibold text-ink">合并 {selectedForMerge.length} 条记忆</h3>
            <p className="text-xs text-ink-muted">合并后会保留全部原始记录链接与标签，请整理合并后的正文：</p>
            <Textarea rows={5} value={mergeContent} onChange={(e) => setMergeContent(e.target.value)} />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowMerge(false)}>取消</Button>
              <Button variant="primary" onClick={handleMerge}>确认合并</Button>
            </div>
          </Card>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="永久删除这条记忆？"
        description="系统会写入永久删除标记（Tombstone）并同步从数据库与向量索引中移除该记录。"
        confirmLabel="确认永久删除"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </div>
  );
}
