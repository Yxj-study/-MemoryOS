import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  BookmarkCheck,
  Check,
  Cloud,
  Cpu,
  Edit3,
  EyeOff,
  PanelLeft,
  Paperclip,
  Plus,
  RefreshCw,
  Send,
  Shield,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import {
  apiFetch,
  streamChat,
  type ConversationItem,
  type MemoryItem,
  type MessageItem,
  type ModelsResponse,
} from "@/lib/api";
import { cn, formatDate, PRIVACY_LABELS } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select } from "@/components/ui/primitives";
import { MarkdownView } from "@/components/MarkdownView";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ZhiqiuAvatar } from "@/components/BrandArt";

interface LocalChatMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  provider?: string;
  model?: string;
  isLocal?: boolean;
  retrieved?: Array<{ memory_id: string; content: string; event_time: string; score: number }>;
  extracted?: MemoryItem[];
}

export function ChatPage() {
  const {
    pendingChatPrompt,
    setPendingChatPrompt,
    activeConversationId,
    setActiveConversationId,
    openDrawer,
    showToast,
  } = useAppStore();
  const qc = useQueryClient();

  const [messages, setMessages] = useState<LocalChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [privacy, setPrivacy] = useState<"public" | "private" | "highly_sensitive">("private");
  const [explicitCloudConsent, setExplicitCloudConsent] = useState(false);
  const [showMobileHistory, setShowMobileHistory] = useState(false);
  const [ephemeral, setEphemeral] = useState(false);
  const [selectedProvider, setSelectedProvider] = useState<string>("");
  const [streaming, setStreaming] = useState(false);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");
  const [editingMsgId, setEditingMsgId] = useState<string | null>(null);
  const [editMsgText, setEditMsgText] = useState("");
  const [deleteConvTarget, setDeleteConvTarget] = useState<ConversationItem | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const justCreatedConvRef = useRef<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const { data: conversations = [] } = useQuery({
    queryKey: ["conversations"],
    queryFn: () => apiFetch<ConversationItem[]>("/api/v1/conversations?limit=100"),
  });

  const { data: models } = useQuery({
    queryKey: ["models"],
    queryFn: () => apiFetch<ModelsResponse>("/api/v1/models"),
  });

  const { data: identity } = useQuery({
    queryKey: ["identity"],
    queryFn: () =>
      apiFetch<{ ai_name: string; ai_nickname?: string; avatar_style?: string }>("/api/v1/identity"),
  });
  const aiDisplayName = identity?.ai_nickname?.trim() || identity?.ai_name?.trim() || "拾忆";
  const aiAvatarStyle = identity?.avatar_style || "wutong-teal";

  // Load messages when selecting an existing conversation
  useEffect(() => {
    if (!activeConversationId) {
      setMessages([]);
      return;
    }
    if (justCreatedConvRef.current === activeConversationId) {
      justCreatedConvRef.current = null;
      return;
    }
    let cancelled = false;
    apiFetch<MessageItem[]>(`/api/v1/conversations/${activeConversationId}/messages`)
      .then((list) => {
        if (cancelled) return;
        setMessages(
          list
            .filter((m) => m.role === "user" || m.role === "assistant")
            .map((m) => ({
              id: m.message_id,
              role: m.role as "user" | "assistant",
              content: m.content,
              provider: typeof m.metadata?.provider === "string" ? m.metadata.provider : undefined,
              model: typeof m.metadata?.model === "string" ? m.metadata.model : undefined,
              isLocal: typeof m.metadata?.is_local === "boolean" ? m.metadata.is_local : undefined,
              retrieved: Array.isArray(m.metadata?.retrieved_memories)
                ? (m.metadata.retrieved_memories as LocalChatMsg["retrieved"])
                : undefined,
            }))
        );
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [activeConversationId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  // Handle prompt routed from Home page
  useEffect(() => {
    if (pendingChatPrompt) {
      const p = pendingChatPrompt;
      setPendingChatPrompt(null);
      setInput(p);
      setTimeout(() => sendMessage(p), 50);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingChatPrompt]);

  const sendMessage = async (overrideText?: string) => {
    const content = (overrideText ?? input).trim();
    if (!content || streaming) return;
    setInput("");
    setStreaming(true);

    const tempUserId = `tmp_u_${Date.now()}`;
    const tempAsstId = `tmp_a_${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: tempUserId, role: "user", content },
      { id: tempAsstId, role: "assistant", content: "" },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChat(
        {
          message: content,
          conversation_id: ephemeral ? null : activeConversationId,
          privacy_level: privacy,
          auto_extract: !ephemeral,
          require_extract_confirm: true,
          ephemeral,
          requested_provider: selectedProvider || null,
          explicit_cloud_consent: explicitCloudConsent,
        },
        (evt) => {
          if (evt.type === "meta") {
            if (!ephemeral && evt.conversation_id && evt.conversation_id !== activeConversationId) {
              justCreatedConvRef.current = evt.conversation_id;
              setActiveConversationId(evt.conversation_id);
            }
            setMessages((prev) =>
              prev.map((m) => {
                if (m.id === tempUserId && evt.user_message_id) {
                  return { ...m, id: evt.user_message_id };
                }
                if (m.id === tempAsstId) {
                  return {
                    ...m,
                    provider: evt.provider,
                    model: evt.model,
                    isLocal: evt.is_local,
                    retrieved: evt.retrieved_memories || [],
                  };
                }
                return m;
              })
            );
          } else if (evt.type === "delta" && evt.content) {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAsstId ? { ...m, content: m.content + evt.content } : m))
            );
          } else if (evt.type === "done") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId
                  ? {
                      ...m,
                      id: evt.assistant_message_id || m.id,
                      extracted: evt.extracted_memories || [],
                    }
                  : m
              )
            );
            qc.invalidateQueries({ queryKey: ["conversations"] });
            qc.invalidateQueries({ queryKey: ["home-summary"] });
          } else if (evt.type === "error") {
            showToast(evt.detail || "生成失败", "error");
          }
        },
        controller.signal
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        const msg = (e as Error).message;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAsstId
              ? {
                  ...m,
                  content: `> 已阻止或未能调用模型：${msg}\n\n提示：私密记忆默认仅使用本地 Ollama 处理，绝不会静默发送至云端。你可以前往「模型设置」检查本地 Ollama，或将本次对话隐私等级切换为「公开」后再使用云端模型。`,
                }
              : m
          )
        );
        showToast(msg, "error");
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const stopGeneration = () => {
    abortRef.current?.abort();
    setStreaming(false);
  };

  const handleRegenerate = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (lastUser) sendMessage(lastUser.content);
  };

  const handleSaveAsMemory = async (msgId: string) => {
    if (msgId.startsWith("tmp_")) return;
    try {
      await apiFetch(`/api/v1/messages/${msgId}/save-memory`, {
        method: "POST",
        body: JSON.stringify({ memory_type: "episodic", importance: 0.85 }),
      });
      qc.invalidateQueries({ queryKey: ["memories"] });
      showToast("已将这条消息保存为长期记忆", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleConfirmExtracted = async (msgId: string, memId: string, accept: boolean) => {
    try {
      await apiFetch(`/api/v1/memories/${memId}/${accept ? "confirm" : "reject"}`, { method: "POST" });
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId
            ? { ...m, extracted: (m.extracted || []).filter((em) => em.memory_id !== memId) }
            : m
        )
      );
      qc.invalidateQueries({ queryKey: ["memories"] });
      showToast(accept ? "已确认保存为长期记忆" : "已忽略该候选记忆", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleUploadInChat = async (file: File) => {
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("privacy_level", privacy);
      fd.append("extract_memories", "true");
      const rep = await apiFetch<{ memories_extracted: number }>("/api/v1/import/document/upload", {
        method: "POST",
        body: fd,
      });
      showToast(`已导入《${file.name}》，提取 ${rep.memories_extracted} 条记忆，现在可直接围绕其提问`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleRenameConv = async (id: string) => {
    if (!renameText.trim()) return;
    await apiFetch(`/api/v1/conversations/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ title: renameText.trim() }),
    });
    setRenamingId(null);
    qc.invalidateQueries({ queryKey: ["conversations"] });
  };

  const handleFavoriteConv = async (c: ConversationItem) => {
    await apiFetch(`/api/v1/conversations/${c.conversation_id}/favorite`, {
      method: "POST",
      body: JSON.stringify({ favorited: !c.favorited }),
    });
    qc.invalidateQueries({ queryKey: ["conversations"] });
  };

  const handleDeleteConv = async () => {
    if (!deleteConvTarget) return;
    await apiFetch(`/api/v1/conversations/${deleteConvTarget.conversation_id}`, { method: "DELETE" });
    if (activeConversationId === deleteConvTarget.conversation_id) {
      setActiveConversationId(null);
      setMessages([]);
    }
    setDeleteConvTarget(null);
    qc.invalidateQueries({ queryKey: ["conversations"] });
    showToast("对话已删除", "ok");
  };

  const handleSaveEditedMessage = async (msgId: string) => {
    if (!editMsgText.trim()) return;
    try {
      await apiFetch(`/api/v1/messages/${msgId}`, {
        method: "PATCH",
        body: JSON.stringify({ content: editMsgText.trim() }),
      });
      setMessages((prev) => prev.map((m) => (m.id === msgId ? { ...m, content: editMsgText.trim() } : m)));
      setEditingMsgId(null);
      showToast("消息已更新", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const providerList = models ? Object.values(models.registered_providers) : [];

  return (
    <div className="h-full min-h-0 flex relative">
      {/* Mobile History Drawer Backdrop */}
      {showMobileHistory && (
        <div
          className="fixed inset-0 z-40 bg-black/40 md:hidden"
          onClick={() => setShowMobileHistory(false)}
        />
      )}

      {/* History Conversations List (Static sidebar on Desktop, Slide-over Drawer on Mobile) */}
      <div
        className={cn(
          "border-r border-border bg-surface flex-col shrink-0 transition-transform",
          "fixed md:static inset-y-0 left-0 z-50 w-72 md:w-64 shadow-soft md:shadow-none md:bg-surface/50",
          showMobileHistory ? "flex" : "hidden md:flex"
        )}
      >
        <div className="p-3 border-b border-border flex items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            className="flex-1 justify-center"
            onClick={() => {
              setActiveConversationId(null);
              setMessages([]);
              setEphemeral(false);
              setShowMobileHistory(false);
            }}
            data-testid="new-chat-btn"
          >
            <Plus className="w-3.5 h-3.5" />
            新对话
          </Button>
          <Button
            variant={ephemeral ? "warm" : "secondary"}
            size="icon"
            title="临时对话模式（不保存历史、不提取记忆）"
            onClick={() => {
              setEphemeral(!ephemeral);
              if (!ephemeral) {
                setActiveConversationId(null);
                setMessages([]);
              }
              setShowMobileHistory(false);
            }}
          >
            <EyeOff className="w-3.5 h-3.5" />
          </Button>
          <button
            onClick={() => setShowMobileHistory(false)}
            className="md:hidden p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-card"
            aria-label="关闭会话列表"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 && (
            <div className="text-center text-xs text-ink-subtle py-10 px-3">
              还没有历史会话，发送第一条消息即可自动保存。
            </div>
          )}
          {conversations.map((c) => {
            const active = activeConversationId === c.conversation_id && !ephemeral;
            return (
              <div
                key={c.conversation_id}
                className={cn(
                  "group rounded-xl px-2.5 py-2 transition-colors flex items-center gap-1.5",
                  active ? "bg-card border border-border shadow-card" : "hover:bg-card/60"
                )}
              >
                {renamingId === c.conversation_id ? (
                  <div className="flex items-center gap-1 flex-1">
                    <Input
                      value={renameText}
                      onChange={(e) => setRenameText(e.target.value)}
                      className="h-7 text-xs px-2"
                      onKeyDown={(e) => e.key === "Enter" && handleRenameConv(c.conversation_id)}
                      autoFocus
                    />
                    <button onClick={() => handleRenameConv(c.conversation_id)} className="text-accent p-1">
                      <Check className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ) : (
                  <>
                    <button
                      onClick={() => {
                        setEphemeral(false);
                        setActiveConversationId(c.conversation_id);
                        setShowMobileHistory(false);
                      }}
                      className="flex-1 text-left min-w-0"
                    >
                      <div className="text-xs font-medium text-ink truncate">{c.title}</div>
                      <div className="text-[10px] text-ink-subtle mt-0.5">{formatDate(c.source_created_at)}</div>
                    </button>
                    <div className="hidden group-hover:flex items-center gap-0.5 shrink-0">
                      <button
                        onClick={() => handleFavoriteConv(c)}
                        title={c.favorited ? "取消收藏" : "收藏对话"}
                        className="p-1 text-ink-muted hover:text-warm"
                      >
                        {c.favorited ? <BookmarkCheck className="w-3.5 h-3.5 text-warm" /> : <Bookmark className="w-3.5 h-3.5" />}
                      </button>
                      <button
                        onClick={() => {
                          setRenamingId(c.conversation_id);
                          setRenameText(c.title);
                        }}
                        title="重命名"
                        className="p-1 text-ink-muted hover:text-ink"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => setDeleteConvTarget(c)}
                        title="删除对话"
                        className="p-1 text-ink-muted hover:text-danger"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Main Chat Canvas */}
      <div className="flex-1 flex flex-col min-w-0 min-h-0 bg-canvas">
        {/* Top Context & Privacy Status Bar */}
        <div className="min-h-12 px-3 sm:px-5 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 bg-card/70">
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 min-w-0 flex-1">
            <button
              onClick={() => setShowMobileHistory(true)}
              className="md:hidden inline-flex items-center gap-1 px-2.5 h-8 rounded-xl bg-surface border border-border text-xs text-ink shrink-0"
              aria-label="打开历史会话"
            >
              <PanelLeft className="w-3.5 h-3.5 text-accent" />
              会话
            </button>

            <Select
              value={selectedProvider}
              onChange={(e) => setSelectedProvider(e.target.value)}
              className="h-8 text-xs max-w-[155px] sm:max-w-[210px]"
              aria-label="选择对话模型"
            >
              <option value="">自动路由（隐私优先）</option>
              {providerList.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.label || p.name} ({p.model}) {p.is_local ? "[本地]" : "[云端]"}
                </option>
              ))}
            </Select>

            <Select
              value={privacy}
              onChange={(e) => setPrivacy(e.target.value as typeof privacy)}
              className="h-8 text-xs max-w-[135px] sm:max-w-none"
              data-testid="chat-privacy-select"
            >
              <option value="private">私人（默认本地）</option>
              <option value="public">公开（可用云端）</option>
              <option value="highly_sensitive">高度敏感（禁出网）</option>
            </Select>

            {privacy === "private" && (
              <button
                type="button"
                onClick={() => setExplicitCloudConsent((v) => !v)}
                className={cn(
                  "h-8 px-2.5 rounded-xl border text-[11px] font-medium inline-flex items-center gap-1 transition-colors shrink-0",
                  explicitCloudConsent
                    ? "bg-accent-soft border-accent text-accent"
                    : "bg-surface border-border text-ink-muted hover:text-ink"
                )}
                title="开启后允许将本会话私人内容发往你配置的云端模型（如智谱 GLM）"
              >
                <Cloud className="w-3 h-3" />
                {explicitCloudConsent ? "已授权云端" : "允许云端"}
              </button>
            )}
          </div>

          <div className="hidden sm:flex items-center gap-2 shrink-0">
            {ephemeral && (
              <Badge tone="warm">
                <EyeOff className="w-3 h-3" />
                临时对话（不入账本）
              </Badge>
            )}
            <Badge tone={privacy === "public" ? "neutral" : "accent"}>
              <Shield className="w-3 h-3" />
              {PRIVACY_LABELS[privacy]}
            </Badge>
          </div>
        </div>

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto px-3.5 sm:px-6 py-4 sm:py-6">
          <div className="max-w-3xl mx-auto space-y-6">
            {messages.length === 0 && (
              <div className="text-center py-16 space-y-3.5">
                <ZhiqiuAvatar size={60} styleKey={aiAvatarStyle} breathing className="mx-auto" />
                <h2 className="text-lg font-serif font-semibold text-ink">
                  {ephemeral ? "临时对话空间" : `和${aiDisplayName}开始一段对话`}
                </h2>
                <p className="text-xs text-ink-muted max-w-md mx-auto leading-relaxed">
                  每次回答都会结合你的真实历史记忆并标注引用来源；没有记录时会坦诚说明不知道，绝不虚构经历。
                </p>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={cn("flex flex-col gap-2", m.role === "user" ? "items-end" : "items-start")}>
                <div
                  className={cn(
                    "max-w-[85%] rounded-2xl px-4 py-3 text-sm",
                    m.role === "user"
                      ? "bg-accent text-accent-fg shadow-card"
                      : "bg-card border border-border text-ink shadow-card"
                  )}
                >
                  {editingMsgId === m.id ? (
                    <div className="space-y-2 min-w-[260px]">
                      <textarea
                        value={editMsgText}
                        onChange={(e) => setEditMsgText(e.target.value)}
                        className="w-full p-2 rounded-lg bg-canvas text-ink text-xs border border-border"
                        rows={3}
                      />
                      <div className="flex justify-end gap-1.5">
                        <Button size="sm" variant="secondary" onClick={() => setEditingMsgId(null)}>
                          取消
                        </Button>
                        <Button size="sm" variant="primary" onClick={() => handleSaveEditedMessage(m.id)}>
                          保存
                        </Button>
                      </div>
                    </div>
                  ) : m.role === "user" ? (
                    <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                  ) : (
                    <MarkdownView content={m.content || (streaming ? "正在思考并检索记忆..." : "")} />
                  )}
                </div>

                {/* Assistant metadata: local/cloud badge + cited memories + actions */}
                {m.role === "assistant" && (
                  <div className="max-w-[85%] space-y-2">
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-subtle">
                      {m.provider && (
                        <Badge tone={m.isLocal ? "accent" : "neutral"}>
                          {m.isLocal ? <Cpu className="w-3 h-3" /> : <Cloud className="w-3 h-3" />}
                          {m.isLocal ? "本地模型" : "云端模型"} · {m.provider}/{m.model}
                        </Badge>
                      )}
                      {!ephemeral && !m.id.startsWith("tmp_") && (
                        <button
                          onClick={() => handleSaveAsMemory(m.id)}
                          className="hover:text-accent transition-colors inline-flex items-center gap-1"
                        >
                          <Sparkles className="w-3 h-3" />
                          存为长期记忆
                        </button>
                      )}
                      {!streaming && (
                        <button
                          onClick={handleRegenerate}
                          className="hover:text-ink transition-colors inline-flex items-center gap-1"
                        >
                          <RefreshCw className="w-3 h-3" />
                          重新生成
                        </button>
                      )}
                    </div>

                    {/* Cited historical memories */}
                    {m.retrieved && m.retrieved.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 items-center">
                        <span className="text-[11px] text-ink-subtle">引用历史记忆：</span>
                        {m.retrieved.map((r) => (
                          <button
                            key={r.memory_id}
                            onClick={() => openDrawer({ kind: "memory", memoryId: r.memory_id })}
                            className="text-[11px] px-2.5 py-1 rounded-full bg-surface border border-border hover:border-accent/50 text-ink-muted hover:text-accent transition-colors max-w-[260px] truncate"
                            title="点击查看完整记忆原文与版本"
                          >
                            {formatDate(r.event_time)} · {r.content.slice(0, 26)}
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Auto-extracted candidate memory confirmation */}
                    {m.extracted && m.extracted.length > 0 && (
                      <Card className="p-3 bg-surface/70 space-y-2">
                        <div className="text-[11px] font-medium text-accent">
                          系统提取了 {m.extracted.length} 条新记忆，请确认是否长期保留：
                        </div>
                        {m.extracted.map((em) => (
                          <div key={em.memory_id} className="flex items-start justify-between gap-2 text-xs bg-card p-2.5 rounded-xl border border-border">
                            <div className="space-y-1">
                              <div className="text-ink leading-relaxed">{em.content}</div>
                              {em.extraction_reason && (
                                <div className="text-[11px] text-ink-subtle">记住原因：{em.extraction_reason}</div>
                              )}
                            </div>
                            <div className="flex items-center gap-1 shrink-0">
                              <Button size="icon" variant="primary" title="确认保留" onClick={() => handleConfirmExtracted(m.id, em.memory_id, true)}>
                                <Check className="w-3.5 h-3.5" />
                              </Button>
                              <Button size="icon" variant="ghost" title="拒绝" onClick={() => handleConfirmExtracted(m.id, em.memory_id, false)}>
                                <X className="w-3.5 h-3.5" />
                              </Button>
                            </div>
                          </div>
                        ))}
                      </Card>
                    )}
                  </div>
                )}

                {/* User message actions */}
                {m.role === "user" && !ephemeral && !m.id.startsWith("tmp_") && editingMsgId !== m.id && (
                  <div className="flex items-center gap-2 text-[11px] text-ink-subtle">
                    <button
                      onClick={() => {
                        setEditingMsgId(m.id);
                        setEditMsgText(m.content);
                      }}
                      className="hover:text-ink inline-flex items-center gap-1"
                    >
                      <Edit3 className="w-3 h-3" />
                      编辑
                    </button>
                    <button onClick={() => handleSaveAsMemory(m.id)} className="hover:text-accent inline-flex items-center gap-1">
                      <Sparkles className="w-3 h-3" />
                      存为记忆
                    </button>
                  </div>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>
        </div>

        {/* Bottom Composer */}
        <div className="p-4 border-t border-border bg-card/70">
          <div className="max-w-3xl mx-auto">
            <Card className="p-2.5 flex items-end gap-2">
              <Button
                variant="ghost"
                size="icon"
                title="上传文档作为记忆参考"
                onClick={() => fileRef.current?.click()}
              >
                <Paperclip className="w-4 h-4" />
              </Button>
              <input
                ref={fileRef}
                type="file"
                className="hidden"
                accept=".md,.txt,.json,.jsonl,.docx,.pdf"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleUploadInChat(f);
                  e.target.value = "";
                }}
              />
              <textarea
                rows={2}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
                data-testid="chat-input"
                placeholder="输入消息（Enter 发送，Shift + Enter 换行）..."
                className="flex-1 bg-transparent text-sm text-ink placeholder:text-ink-subtle focus:outline-none resize-none py-1.5"
              />
              {streaming ? (
                <Button variant="danger" size="sm" onClick={stopGeneration}>
                  <Square className="w-3.5 h-3.5" />
                  停止
                </Button>
              ) : (
                <Button variant="primary" size="sm" onClick={() => sendMessage()} disabled={!input.trim()} data-testid="chat-send">
                  <Send className="w-3.5 h-3.5" />
                  发送
                </Button>
              )}
            </Card>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(deleteConvTarget)}
        title="删除这段对话？"
        description={`将删除对话「${deleteConvTarget?.title || ""}」及其消息记录（不会删除已提取并保存的长期记忆）。`}
        confirmLabel="确认删除"
        onCancel={() => setDeleteConvTarget(null)}
        onConfirm={handleDeleteConv}
      />
    </div>
  );
}
