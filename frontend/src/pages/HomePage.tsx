import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Calendar,
  Compass,
  FileUp,
  MessageSquare,
  PenLine,
  Search,
  Send,
  Sparkles,
  Target,
  Upload,
} from "lucide-react";
import { apiFetch, type ConversationItem, type MemoryItem } from "@/lib/api";
import { formatDate, getGreetingByHour, MEMORY_TYPE_LABELS } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, EmptyState, Select } from "@/components/ui/primitives";

interface HomeSummary {
  user_display_name: string;
  ai_name: string;
  onboarding_completed: boolean;
  has_any_data: boolean;
  recent_conversations: ConversationItem[];
  recent_memories: MemoryItem[];
  on_this_day: MemoryItem[];
  unfinished_goals: MemoryItem[];
  worth_reviewing: MemoryItem[];
}

export function HomePage() {
  const { setActivePage, setPendingChatPrompt, setActiveConversationId, openDrawer, showToast } = useAppStore();
  const qc = useQueryClient();

  const [mode, setMode] = useState<"chat" | "note" | "search">("chat");
  const [text, setText] = useState("");
  const [noteType, setNoteType] = useState("episodic");
  const [notePrivacy, setNotePrivacy] = useState("private");
  const [submitting, setSubmitting] = useState(false);
  const [searchResults, setSearchResults] = useState<Array<{ memory: MemoryItem; score: number }> | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const { data: summary, isLoading } = useQuery({
    queryKey: ["home-summary"],
    queryFn: () => apiFetch<HomeSummary>("/api/v1/home/summary"),
  });

  const greeting = getGreetingByHour();
  const displayName = summary?.user_display_name?.trim();
  const titleGreeting = displayName ? `${greeting}，${displayName}。` : `${greeting}。`;

  const handleSubmit = async () => {
    const clean = text.trim();
    if (!clean) return;
    if (mode === "chat") {
      setPendingChatPrompt(clean);
      setActiveConversationId(null);
      setActivePage("chat");
      return;
    }
    if (mode === "note") {
      setSubmitting(true);
      try {
        await apiFetch("/api/v1/memories", {
          method: "POST",
          body: JSON.stringify({
            content: clean,
            memory_type: noteType,
            privacy_level: notePrivacy,
            importance: noteType === "goal" ? 0.85 : 0.72,
          }),
        });
        setText("");
        await qc.invalidateQueries({ queryKey: ["home-summary"] });
        await qc.invalidateQueries({ queryKey: ["memories"] });
        showToast("已存入你的开放主账本并同步索引", "ok");
      } catch (e) {
        showToast((e as Error).message, "error");
      } finally {
        setSubmitting(false);
      }
      return;
    }
    if (mode === "search") {
      setSubmitting(true);
      try {
        const res = await apiFetch<{ results: Array<{ memory: MemoryItem; score: number }> }>(
          "/api/v1/memories/search",
          { method: "POST", body: JSON.stringify({ query: clean, top_k: 6 }) }
        );
        setSearchResults(res.results || []);
      } catch (e) {
        showToast((e as Error).message, "error");
      } finally {
        setSubmitting(false);
      }
    }
  };

  const handleQuickFileUpload = async (file: File) => {
    const lower = file.name.toLowerCase();
    if (lower.endsWith(".zip") || lower.includes("conversations")) {
      setActivePage("data");
      showToast("已为你打开「数据管理」，可使用 ChatGPT 专属导入向导", "info");
      return;
    }
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("privacy_level", "private");
      fd.append("extract_memories", "true");
      const rep = await apiFetch<{ memories_extracted: number }>("/api/v1/import/document/upload", {
        method: "POST",
        body: fd,
      });
      await qc.invalidateQueries({ queryKey: ["home-summary"] });
      showToast(`文件《${file.name}》已导入，提取 ${rep.memories_extracted} 条记忆`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto px-6 py-10 space-y-10">
      {/* Warm Greeting */}
      <header className="text-center space-y-2 pt-3">
        <h1 className="text-3xl font-serif font-semibold text-ink tracking-tight" data-testid="home-greeting">
          {titleGreeting}
        </h1>
        <p className="text-sm text-ink-muted">今天有什么值得记住的事情吗？</p>
      </header>

      {/* Center Large Calm Composer */}
      <Card className="p-4 shadow-soft">
        <div className="flex flex-wrap items-center gap-1.5 pb-3 mb-2 border-b border-border/70">
          {[
            { id: "chat", label: "开始聊天", icon: MessageSquare },
            { id: "note", label: "记录一件事", icon: PenLine },
            { id: "search", label: "搜索过去的记忆", icon: Search },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => {
                setMode(tab.id as typeof mode);
                setSearchResults(null);
              }}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                mode === tab.id
                  ? "bg-accent-soft text-accent"
                  : "text-ink-muted hover:text-ink hover:bg-surface"
              }`}
            >
              <tab.icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          ))}
          <button
            onClick={() => fileRef.current?.click()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-ink-muted hover:text-ink hover:bg-surface transition-colors ml-auto"
          >
            <Upload className="w-3.5 h-3.5" />
            上传文件
          </button>
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            accept=".md,.txt,.json,.jsonl,.docx,.pdf,.zip"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleQuickFileUpload(f);
              e.target.value = "";
            }}
          />
        </div>

        <textarea
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
              e.preventDefault();
              handleSubmit();
            }
          }}
          data-testid="home-composer"
          placeholder={
            mode === "chat"
              ? `和「${summary?.ai_name || "拾忆"}」聊聊今天，或问问过去的自己...（Ctrl + Enter 发送）`
              : mode === "note"
              ? "写下今天发生的一件事、一个愿望或一次想法变化..."
              : "输入关键词、年份或人物，混合检索你的长期记忆..."
          }
          className="w-full bg-transparent text-sm text-ink placeholder:text-ink-subtle focus:outline-none resize-none leading-relaxed"
        />

        <div className="flex flex-wrap items-center justify-between gap-2 pt-3 mt-1 border-t border-border/60">
          <div className="flex items-center gap-2">
            {mode === "note" && (
              <>
                <Select value={noteType} onChange={(e) => setNoteType(e.target.value)} className="h-8 text-xs">
                  <option value="episodic">情景记忆</option>
                  <option value="goal">目标与愿望</option>
                  <option value="emotional">情感记忆</option>
                  <option value="semantic">知识与偏好</option>
                  <option value="growth">成长与变化</option>
                  <option value="relationship">人物关系</option>
                </Select>
                <Select value={notePrivacy} onChange={(e) => setNotePrivacy(e.target.value)} className="h-8 text-xs">
                  <option value="private">私人（仅本地）</option>
                  <option value="public">公开</option>
                  <option value="highly_sensitive">高度敏感（严禁出网）</option>
                </Select>
              </>
            )}
            {mode !== "note" && (
              <span className="text-[11px] text-ink-subtle">
                按 Ctrl + Enter 快速提交 · 原始记录均保存在本地开放账本
              </span>
            )}
          </div>
          <Button variant="primary" size="sm" onClick={handleSubmit} disabled={submitting || !text.trim()} data-testid="home-submit">
            <Send className="w-3.5 h-3.5" />
            {mode === "chat" ? "开始对话" : mode === "note" ? "存入记忆" : "检索记忆"}
          </Button>
        </div>

        {/* Inline search results */}
        {searchResults !== null && (
          <div className="mt-4 pt-4 border-t border-border space-y-2">
            <div className="text-xs font-medium text-ink-muted">检索结果（{searchResults.length}）</div>
            {searchResults.length === 0 ? (
              <div className="text-xs text-ink-subtle py-3">没有找到匹配的真实记忆记录。</div>
            ) : (
              searchResults.map((r) => (
                <button
                  key={r.memory.memory_id}
                  onClick={() => openDrawer({ kind: "memory", memoryId: r.memory.memory_id })}
                  className="w-full text-left p-3 rounded-xl bg-surface/60 hover:bg-surface transition-colors"
                >
                  <div className="text-sm text-ink line-clamp-2">{r.memory.content}</div>
                  <div className="text-[11px] text-ink-subtle mt-1">
                    {formatDate(r.memory.event_time)} · {MEMORY_TYPE_LABELS[r.memory.memory_type]}
                  </div>
                </button>
              ))
            )}
          </div>
        )}
      </Card>

      {/* Real Data Sections OR Clean New-User Guide (ZERO fake data!) */}
      {isLoading ? (
        <div className="text-center text-xs text-ink-muted py-8">正在读取本地记忆空间...</div>
      ) : !summary?.has_any_data ? (
        <div className="grid md:grid-cols-3 gap-4" data-testid="home-empty-guide">
          <Card className="p-5 flex flex-col justify-between">
            <div>
              <div className="w-9 h-9 rounded-xl bg-accent-soft text-accent flex items-center justify-center mb-3">
                <PenLine className="w-4 h-4" />
              </div>
              <h3 className="text-sm font-semibold text-ink mb-1">写下第一条记忆</h3>
              <p className="text-xs text-ink-muted leading-relaxed">
                在上方切换到「记录一件事」，写下此刻的一个想法或愿望。所有记录会直接写入本机开放 JSONL 账本。
              </p>
            </div>
            <Button variant="ghost" size="sm" className="mt-4 self-start px-0 text-accent" onClick={() => setMode("note")}>
              立即记录 <ArrowUpRight className="w-3.5 h-3.5" />
            </Button>
          </Card>

          <Card className="p-5 flex flex-col justify-between">
            <div>
              <div className="w-9 h-9 rounded-xl bg-warm-soft text-warm flex items-center justify-center mb-3">
                <FileUp className="w-4 h-4" />
              </div>
              <h3 className="text-sm font-semibold text-ink mb-1">导入历史对话</h3>
              <p className="text-xs text-ink-muted leading-relaxed">
                支持一步步导入 ChatGPT 导出的 ZIP / conversations.json 或 Markdown/Word 笔记，保留完整时间线。
              </p>
            </div>
            <Button variant="ghost" size="sm" className="mt-4 self-start px-0 text-warm" onClick={() => setActivePage("data")}>
              打开导入向导 <ArrowUpRight className="w-3.5 h-3.5" />
            </Button>
          </Card>

          <Card className="p-5 flex flex-col justify-between">
            <div>
              <div className="w-9 h-9 rounded-xl bg-surface text-ink-muted flex items-center justify-center mb-3">
                <Compass className="w-4 h-4" />
              </div>
              <h3 className="text-sm font-semibold text-ink mb-1">配置你的 AI 模型</h3>
              <p className="text-xs text-ink-muted leading-relaxed">
                可视化配置智谱、DeepSeek、通义千问或本地 Ollama，API Key 仅保存在系统凭据管理器中。
              </p>
            </div>
            <Button variant="ghost" size="sm" className="mt-4 self-start px-0 text-accent" onClick={() => setActivePage("models")}>
              前往模型设置 <ArrowUpRight className="w-3.5 h-3.5" />
            </Button>
          </Card>
        </div>
      ) : (
        <div className="space-y-8">
          <div className="grid md:grid-cols-2 gap-6">
            {/* Recent Conversations */}
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">最近的对话</h2>
                <button onClick={() => setActivePage("chat")} className="text-xs text-accent hover:underline">
                  全部对话
                </button>
              </div>
              {summary.recent_conversations.length === 0 ? (
                <EmptyState
                  icon={<MessageSquare className="w-4 h-4" />}
                  title="还没有对话记录"
                  description="在上方输入框开始你的第一次对话吧。"
                />
              ) : (
                <div className="space-y-2">
                  {summary.recent_conversations.map((c) => (
                    <button
                      key={c.conversation_id}
                      onClick={() => {
                        setActiveConversationId(c.conversation_id);
                        setActivePage("chat");
                      }}
                      className="w-full text-left p-3.5 rounded-2xl bg-card border border-border hover:border-accent/40 transition-colors flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="text-sm font-medium text-ink truncate">{c.title}</div>
                        <div className="text-[11px] text-ink-subtle mt-0.5">
                          {formatDate(c.source_created_at)} · {c.source === "chatgpt" ? "ChatGPT 导入" : "拾忆对话"}
                        </div>
                      </div>
                      <ArrowUpRight className="w-4 h-4 text-ink-subtle shrink-0" />
                    </button>
                  ))}
                </div>
              )}
            </section>

            {/* Recent Memories */}
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">最近记录的记忆</h2>
                <button onClick={() => setActivePage("memories")} className="text-xs text-accent hover:underline">
                  浏览全部
                </button>
              </div>
              {summary.recent_memories.length === 0 ? (
                <EmptyState
                  icon={<Sparkles className="w-4 h-4" />}
                  title="尚未沉淀记忆"
                  description="对话或记录想法后，记忆会自动整理在这里。"
                />
              ) : (
                <div className="space-y-2">
                  {summary.recent_memories.map((m) => (
                    <button
                      key={m.memory_id}
                      onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                      className="w-full text-left p-3.5 rounded-2xl bg-card border border-border hover:border-accent/40 transition-colors"
                    >
                      <div className="flex items-center gap-2 mb-1">
                        <Badge tone="accent">{MEMORY_TYPE_LABELS[m.memory_type] || m.memory_type}</Badge>
                        <span className="text-[11px] text-ink-subtle">{formatDate(m.event_time)}</span>
                      </div>
                      <div className="text-sm text-ink line-clamp-2 leading-relaxed">{m.content}</div>
                    </button>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* On This Day, Unfinished Goals, Worth Reviewing */}
          <div className="grid md:grid-cols-3 gap-5">
            <Card className="p-4 space-y-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-warm">
                <Calendar className="w-4 h-4" />
                <span>那年今日</span>
              </div>
              {summary.on_this_day.length === 0 ? (
                <p className="text-xs text-ink-subtle leading-relaxed">
                  今天还没有往年同日的记录。随着时间积累，这里会在每年今日为你唤醒当年的片段。
                </p>
              ) : (
                <div className="space-y-2">
                  {summary.on_this_day.map((m) => (
                    <button
                      key={m.memory_id}
                      onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                      className="w-full text-left p-2.5 rounded-xl bg-surface/60 hover:bg-surface transition-colors"
                    >
                      <div className="text-[11px] text-warm mb-0.5">{formatDate(m.event_time)}</div>
                      <div className="text-xs text-ink line-clamp-2">{m.content}</div>
                    </button>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-4 space-y-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-accent">
                <Target className="w-4 h-4" />
                <span>尚未完成的愿望</span>
              </div>
              {summary.unfinished_goals.length === 0 ? (
                <p className="text-xs text-ink-subtle leading-relaxed">
                  还没有记录「目标与愿望」类型的记忆。记录下来后，未来可在「往日的我」中回信对照。
                </p>
              ) : (
                <div className="space-y-2">
                  {summary.unfinished_goals.slice(0, 4).map((m) => (
                    <button
                      key={m.memory_id}
                      onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                      className="w-full text-left p-2.5 rounded-xl bg-surface/60 hover:bg-surface transition-colors"
                    >
                      <div className="text-xs text-ink line-clamp-2">{m.content}</div>
                      <div className="text-[10px] text-ink-subtle mt-1">{formatDate(m.event_time)}</div>
                    </button>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-4 space-y-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-ink-muted">
                <Sparkles className="w-4 h-4" />
                <span>值得回顾的记忆</span>
              </div>
              {summary.worth_reviewing.length === 0 ? (
                <p className="text-xs text-ink-subtle leading-relaxed">暂无可回顾记录。</p>
              ) : (
                <div className="space-y-2">
                  {summary.worth_reviewing.slice(0, 4).map((m) => (
                    <button
                      key={m.memory_id}
                      onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                      className="w-full text-left p-2.5 rounded-xl bg-surface/60 hover:bg-surface transition-colors"
                    >
                      <div className="text-xs text-ink line-clamp-2">{m.content}</div>
                      <div className="text-[10px] text-ink-subtle mt-1">{formatDate(m.event_time)}</div>
                    </button>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
