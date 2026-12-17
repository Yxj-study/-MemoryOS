import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkX, MessageSquare, Sparkles } from "lucide-react";
import { apiFetch, type ConversationItem, type MemoryItem } from "@/lib/api";
import { formatDate, MEMORY_TYPE_LABELS } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Card, EmptyState } from "@/components/ui/primitives";

export function FavoritesPage() {
  const { openDrawer, setActiveConversationId, setActivePage } = useAppStore();
  const qc = useQueryClient();

  const { data: favMemories = [] } = useQuery({
    queryKey: ["memories", "favorited"],
    queryFn: () => apiFetch<MemoryItem[]>("/api/v1/memories?favorited_only=true"),
  });

  const { data: conversations = [] } = useQuery({
    queryKey: ["conversations"],
    queryFn: () => apiFetch<ConversationItem[]>("/api/v1/conversations?limit=200"),
  });

  const favConvs = conversations.filter((c) => c.favorited);

  const removeFavMemory = async (id: string) => {
    await apiFetch(`/api/v1/memories/${id}/favorite`, {
      method: "POST",
      body: JSON.stringify({ favorited: false }),
    });
    qc.invalidateQueries({ queryKey: ["memories"] });
  };

  const removeFavConv = async (id: string) => {
    await apiFetch(`/api/v1/conversations/${id}/favorite`, {
      method: "POST",
      body: JSON.stringify({ favorited: false }),
    });
    qc.invalidateQueries({ queryKey: ["conversations"] });
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-8">
      <div>
        <h1 className="text-2xl font-serif font-semibold text-ink">收藏夹</h1>
        <p className="text-xs text-ink-muted mt-1">珍藏你标记过的关键记忆与重要对话，随时安静回看。</p>
      </div>

      {favMemories.length === 0 && favConvs.length === 0 ? (
        <EmptyState
          icon={<Bookmark className="w-5 h-5" />}
          title="收藏夹还是空的"
          description="在「我的记忆」或「开始对话」中点击书签图标，即可把想反复回顾的内容收藏到这里。"
        />
      ) : (
        <div className="space-y-8">
          <section className="space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-warm" />
              收藏的记忆（{favMemories.length}）
            </h2>
            <div className="grid md:grid-cols-2 gap-3.5">
              {favMemories.map((m) => (
                <Card key={m.memory_id} className="p-4 flex items-start justify-between gap-3">
                  <button onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })} className="text-left flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <Badge tone="accent">{MEMORY_TYPE_LABELS[m.memory_type]}</Badge>
                      <span className="text-[11px] text-ink-subtle">{formatDate(m.event_time)}</span>
                    </div>
                    <p className="text-sm text-ink leading-relaxed line-clamp-3">{m.content}</p>
                  </button>
                  <button onClick={() => removeFavMemory(m.memory_id)} title="取消收藏" className="text-ink-subtle hover:text-danger p-1">
                    <BookmarkX className="w-4 h-4" />
                  </button>
                </Card>
              ))}
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted flex items-center gap-1.5">
              <MessageSquare className="w-4 h-4 text-accent" />
              收藏的对话（{favConvs.length}）
            </h2>
            <div className="space-y-2">
              {favConvs.map((c) => (
                <Card key={c.conversation_id} className="p-4 flex items-center justify-between gap-3">
                  <button
                    onClick={() => {
                      setActiveConversationId(c.conversation_id);
                      setActivePage("chat");
                    }}
                    className="text-left flex-1"
                  >
                    <div className="text-sm font-medium text-ink">{c.title}</div>
                    <div className="text-[11px] text-ink-subtle mt-0.5">{formatDate(c.source_created_at)}</div>
                  </button>
                  <button onClick={() => removeFavConv(c.conversation_id)} title="取消收藏" className="text-ink-subtle hover:text-danger p-1">
                    <BookmarkX className="w-4 h-4" />
                  </button>
                </Card>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
