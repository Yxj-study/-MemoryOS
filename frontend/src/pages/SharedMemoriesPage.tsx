import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookHeart, Bookmark, HeartHandshake, MessageSquare, Plus, Sparkles, Trash2 } from "lucide-react";
import { apiFetch, type ConversationItem } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, EmptyState, Input, Textarea } from "@/components/ui/primitives";
import { ZhiqiuAvatar } from "@/components/BrandArt";

interface SharedResp {
  first_conversation: ConversationItem | null;
  identity: {
    ai_name: string;
    ai_nickname?: string;
    avatar_style?: string;
    created_at: string;
    persona_description: string;
    language_style: string;
    user_address: string;
    version: number;
    shared_expressions: string[];
    shared_experiences: Array<{ recorded_at?: string; event?: string; note?: string }>;
    model_history: Array<{ switched_at?: string; provider?: string; model?: string; reason?: string }>;
    consciousness_disclaimer: string;
  };
  identity_history: Array<{ version: number; updated_at: string; change_note: string; ai_name: string }>;
  favorite_conversations: ConversationItem[];
  albums: Array<{
    album_id: string;
    title: string;
    description: string;
    tone: string;
    memory_ids: string[];
    conversation_ids: string[];
    created_at: string;
  }>;
}

export function SharedMemoriesPage() {
  const { setActiveConversationId, setActivePage, showToast } = useAppStore();
  const qc = useQueryClient();

  const [showNewAlbum, setShowNewAlbum] = useState(false);
  const [albumTitle, setAlbumTitle] = useState("");
  const [albumDesc, setAlbumDesc] = useState("");
  const [newExp, setNewExp] = useState("");

  const { data } = useQuery({
    queryKey: ["shared-memories"],
    queryFn: () => apiFetch<SharedResp>("/api/v1/shared-memories"),
  });

  const handleCreateAlbum = async () => {
    if (!albumTitle.trim()) return;
    await apiFetch("/api/v1/albums", {
      method: "POST",
      body: JSON.stringify({ title: albumTitle.trim(), description: albumDesc.trim() }),
    });
    setShowNewAlbum(false);
    setAlbumTitle("");
    setAlbumDesc("");
    qc.invalidateQueries({ queryKey: ["shared-memories"] });
    showToast("专题记忆册已创建", "ok");
  };

  const handleDeleteAlbum = async (id: string) => {
    await apiFetch(`/api/v1/albums/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["shared-memories"] });
  };

  const handleAddSharedExp = async () => {
    if (!newExp.trim()) return;
    await apiFetch("/api/v1/identity", {
      method: "PATCH",
      body: JSON.stringify({
        add_shared_experience: { event: newExp.trim() },
        change_note: "记录共同经历",
      }),
    });
    setNewExp("");
    qc.invalidateQueries({ queryKey: ["shared-memories"] });
    showToast("已记入 AI 独立身份档案", "ok");
  };

  const ident = data?.identity;

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-7">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-serif font-semibold text-ink">共同记忆</h1>
          <p className="text-xs text-ink-muted mt-1">
            记录你与「{ident?.ai_name || "拾忆"}」之间的第一次对话、重要约定、专题记忆册与人格演变史。
          </p>
        </div>
        <Button variant="primary" size="sm" onClick={() => setShowNewAlbum(true)} data-testid="create-album-btn">
          <Plus className="w-4 h-4" />
          新建专题记忆册
        </Button>
      </div>

      {/* Independent AI Identity Card */}
      {ident && (
        <Card className="p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-center gap-3.5">
              <ZhiqiuAvatar size={52} styleKey={ident.avatar_style || "wutong-teal"} breathing />
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold text-ink">
                    {ident.ai_name}
                    {ident.ai_nickname ? <span className="text-xs text-ink-muted font-normal ml-1.5">({ident.ai_nickname})</span> : null}
                  </h2>
                  <Badge tone="accent">独立身份档案 v{ident.version}</Badge>
                </div>
                <p className="text-xs text-ink-subtle mt-0.5">
                  始建于 {formatDate(ident.created_at)} · 称呼你为“{ident.user_address}”
                </p>
              </div>
            </div>
            <Button variant="secondary" size="sm" onClick={() => setActivePage("settings")}>
              编辑人格设定
            </Button>
          </div>

          <p className="text-sm text-ink-muted leading-relaxed">{ident.persona_description}</p>
          <p className="text-[11px] text-ink-subtle bg-surface px-3 py-2 rounded-xl">
            诚实边界：{ident.consciousness_disclaimer}
          </p>

          <div className="flex gap-2 pt-1">
            <Input
              value={newExp}
              onChange={(e) => setNewExp(e.target.value)}
              placeholder="记录一条你们共同完成的项目或重要约定..."
              onKeyDown={(e) => e.key === "Enter" && handleAddSharedExp()}
            />
            <Button variant="secondary" size="sm" onClick={handleAddSharedExp} className="shrink-0">
              记入共同经历
            </Button>
          </div>

          {ident.shared_experiences.length > 0 && (
            <div className="space-y-1.5 pt-2">
              <div className="text-xs font-medium text-ink-muted">已记录的共同经历与约定</div>
              <div className="grid sm:grid-cols-2 gap-2">
                {ident.shared_experiences.map((e, i) => (
                  <div key={i} className="p-3 rounded-xl bg-surface/70 text-xs text-ink">
                    <div>{e.event || e.note}</div>
                    {e.recorded_at && <div className="text-[10px] text-ink-subtle mt-1">{formatDate(e.recorded_at)}</div>}
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      {/* First Conversation & Favorite Conversations */}
      <div className="grid md:grid-cols-2 gap-5">
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-warm">
            <HeartHandshake className="w-4 h-4" />
            <span>第一次对话</span>
          </div>
          {data?.first_conversation ? (
            <button
              onClick={() => {
                setActiveConversationId(data.first_conversation!.conversation_id);
                setActivePage("chat");
              }}
              className="w-full text-left p-3.5 rounded-xl bg-surface hover:bg-warm-soft/40 transition-colors"
            >
              <div className="text-sm font-medium text-ink">{data.first_conversation.title}</div>
              <div className="text-[11px] text-ink-subtle mt-1">
                {formatDate(data.first_conversation.source_created_at)}
              </div>
            </button>
          ) : (
            <p className="text-xs text-ink-subtle">还没有开始第一段对话。</p>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-accent">
            <Bookmark className="w-4 h-4" />
            <span>收藏的对话（{data?.favorite_conversations.length || 0}）</span>
          </div>
          {!data?.favorite_conversations.length ? (
            <p className="text-xs text-ink-subtle">在对话侧边栏点击书签图标，即可将珍贵对话收入此处。</p>
          ) : (
            <div className="space-y-2">
              {data.favorite_conversations.map((c) => (
                <button
                  key={c.conversation_id}
                  onClick={() => {
                    setActiveConversationId(c.conversation_id);
                    setActivePage("chat");
                  }}
                  className="w-full text-left px-3 py-2 rounded-xl bg-surface hover:bg-accent-soft/40 text-xs flex justify-between"
                >
                  <span className="font-medium text-ink truncate">{c.title}</span>
                  <span className="text-ink-subtle shrink-0">{formatDate(c.source_created_at)}</span>
                </button>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Thematic Memory Albums */}
      <section className="space-y-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted flex items-center gap-1.5">
          <BookHeart className="w-4 h-4 text-accent" />
          专题记忆册
        </h2>
        {!data?.albums.length ? (
          <EmptyState
            icon={<MessageSquare className="w-5 h-5" />}
            title="还没有专题记忆册"
            description="你可以围绕一个人生阶段或长期项目（如研究生生活、机器人计划、求职历程）创建专属记忆册。"
            action={
              <Button variant="primary" size="sm" onClick={() => setShowNewAlbum(true)}>
                创建第一本记忆册
              </Button>
            }
          />
        ) : (
          <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-4">
            {data.albums.map((alb) => (
              <Card key={alb.album_id} className="p-4 flex flex-col justify-between gap-3">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-ink">{alb.title}</h3>
                    <button onClick={() => handleDeleteAlbum(alb.album_id)} className="text-ink-subtle hover:text-danger">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {alb.description && <p className="text-xs text-ink-muted mt-1.5 leading-relaxed">{alb.description}</p>}
                </div>
                <div className="text-[11px] text-ink-subtle">创建于 {formatDate(alb.created_at)}</div>
              </Card>
            ))}
          </div>
        )}
      </section>

      {/* AI Evolution History */}
      {data && data.identity_history.length > 0 && (
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-ink-muted">
            <Sparkles className="w-4 h-4 text-accent" />
            <span>AI 交互风格与模型切换演变记录</span>
          </div>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {data.identity_history.slice().reverse().map((h) => (
              <div key={h.version} className="flex items-center justify-between text-xs py-1.5 border-b border-border/60 last:border-none">
                <div className="flex items-center gap-2">
                  <Badge>v{h.version}</Badge>
                  <span className="text-ink">{h.change_note}</span>
                </div>
                <span className="text-ink-subtle">{formatDate(h.updated_at)}</span>
              </div>
            ))}
          </div>
        </Card>
      )}

      {showNewAlbum && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6 space-y-4 shadow-soft">
            <h3 className="text-base font-semibold text-ink">新建专题记忆册</h3>
            <Input value={albumTitle} onChange={(e) => setAlbumTitle(e.target.value)} placeholder="记忆册名称（如：拾忆的诞生）" data-testid="album-title-input" />
            <Textarea rows={3} value={albumDesc} onChange={(e) => setAlbumDesc(e.target.value)} placeholder="简短描述这本记忆册记录的主题..." />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowNewAlbum(false)}>取消</Button>
              <Button variant="primary" onClick={handleCreateAlbum} data-testid="album-submit-btn">创建</Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
