import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Calendar,
  Camera,
  FileUp,
  History,
  MessageSquare,
  Mic,
  MicOff,
  PenLine,
  Search,
  Send,
  Target,
  Upload,
} from "lucide-react";
import { apiFetch, type ConversationItem, type MemoryItem } from "@/lib/api";
import { formatDate, getGreetingByHour, MEMORY_TYPE_LABELS } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Select } from "@/components/ui/primitives";
import { ZhiqiuAvatar } from "@/components/BrandArt";

interface HomeSummary {
  user_display_name: string;
  ai_name: string;
  ai_nickname?: string;
  avatar_style?: string;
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
  const [listening, setListening] = useState(false);
  const [searchResults, setSearchResults] = useState<Array<{ memory: MemoryItem; score: number }> | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const photoRef = useRef<HTMLInputElement | null>(null);

  const handleVoiceCapture = () => {
    const SpeechRec =
      (window as unknown as { SpeechRecognition?: new () => any; webkitSpeechRecognition?: new () => any })
        .SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => any }).webkitSpeechRecognition;
    if (!SpeechRec) {
      showToast("当前环境暂不支持语音转文字，可直接打字记录（绝不后台录音）", "info");
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = "zh-CN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      setListening(true);
      rec.onresult = (ev: any) => {
        const transcript = ev.results?.[0]?.[0]?.transcript || "";
        if (transcript) {
          setText((prev) => (prev ? `${prev} ${transcript}` : transcript));
          showToast("已将本次语音转为文字（录音已停止）", "ok");
        }
        setListening(false);
      };
      rec.onerror = () => {
        setListening(false);
        showToast("未获取到麦克风授权或语音识别取消", "info");
      };
      rec.onend = () => setListening(false);
      rec.start();
    } catch {
      setListening(false);
      showToast("无法启动语音输入，请检查麦克风权限", "info");
    }
  };

  const handlePhotoCapture = (file: File) => {
    setMode("note");
    const stamp = new Date().toISOString().slice(0, 10);
    setText((prev) =>
      prev
        ? `${prev}\n[随手拍记录 ${stamp}：${file.name}]`
        : `[随手拍记录 ${stamp}：${file.name}] 记录这一刻的想法：`
    );
    showToast(`已关联照片《${file.name}》，补充一句话即可保存为长期记忆`, "ok");
  };

  const { data: summary, isLoading } = useQuery({
    queryKey: ["home-summary"],
    queryFn: () => apiFetch<HomeSummary>("/api/v1/home/summary"),
  });

  const greeting = getGreetingByHour();
  const displayName = summary?.user_display_name?.trim();
  const aiName = summary?.ai_name?.trim() || "拾忆";
  const aiNickname = summary?.ai_nickname?.trim() || "";
  const avatarStyle = summary?.avatar_style || "wutong-teal";
  const titleGreeting = displayName ? `${greeting}，${displayName}。` : `${greeting}。`;

  const companionLine = aiNickname
    ? `我是${aiName}（${aiNickname}），今天有什么想和我分享的吗？`
    : `我是${aiName}，今天有什么想和我分享的吗？`;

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
        showToast("已记录进你的本地记忆账本", "ok");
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
      showToast(`文件《${file.name}》已导入，整理出 ${rep.memories_extracted} 条记忆`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-6 sm:py-10 space-y-8 sm:space-y-10">
      {/* Companion Greeting Hero with Zhiqiu's Breathing Sycamore Avatar */}
      <header className="flex flex-col items-center text-center pt-4 space-y-4">
        <div className="relative">
          <div className="absolute -inset-2 rounded-full bg-autumn-soft/60 blur-md pointer-events-none" />
          <ZhiqiuAvatar size={70} styleKey={avatarStyle} breathing className="relative" />
        </div>
        <div className="space-y-1.5">
          <h1 className="text-[28px] font-serif font-semibold text-ink tracking-tight" data-testid="home-greeting">
            {titleGreeting}
          </h1>
          <p className="text-sm text-ink-muted">{companionLine}</p>
        </div>
      </header>

      {/* Focused Dual-Core Composer: Chat & Record Memory first */}
      <Card className="p-4 sm:p-5 shadow-soft border-border/90">
        <div className="flex flex-wrap items-center gap-2 pb-3 mb-2.5 border-b border-border/70">
          <button
            onClick={() => {
              setMode("chat");
              setSearchResults(null);
            }}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium transition-all ${
              mode === "chat"
                ? "bg-accent text-accent-fg shadow-card"
                : "text-ink-muted hover:text-ink hover:bg-surface"
            }`}
          >
            <MessageSquare className="w-3.5 h-3.5" />
            和{aiNickname || aiName}聊天
          </button>

          <button
            onClick={() => {
              setMode("note");
              setSearchResults(null);
            }}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium transition-all ${
              mode === "note"
                ? "bg-autumn text-white shadow-card"
                : "text-ink-muted hover:text-ink hover:bg-surface"
            }`}
          >
            <PenLine className="w-3.5 h-3.5" />
            记录记忆
          </button>

          <div className="flex items-center gap-1 ml-auto">
            <button
              onClick={() => {
                setMode("search");
                setSearchResults(null);
              }}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs transition-colors ${
                mode === "search"
                  ? "bg-surface text-accent font-medium"
                  : "text-ink-subtle hover:text-ink hover:bg-surface"
              }`}
            >
              <Search className="w-3.5 h-3.5" />
              搜索过去
            </button>
            <button
              onClick={handleVoiceCapture}
              title="按需单次语音输入（不后台监听）"
              className={`inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-xs transition-colors ${
                listening
                  ? "bg-autumn-soft text-autumn font-medium"
                  : "text-ink-subtle hover:text-ink hover:bg-surface"
              }`}
            >
              {listening ? <MicOff className="w-3.5 h-3.5 animate-pulse" /> : <Mic className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">{listening ? "倾听中..." : "语音"}</span>
            </button>
            <button
              onClick={() => photoRef.current?.click()}
              title="拍照或选图随手记录"
              className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-xs text-ink-subtle hover:text-ink hover:bg-surface transition-colors"
            >
              <Camera className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">拍照</span>
            </button>
            <button
              onClick={() => fileRef.current?.click()}
              className="inline-flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-xs text-ink-subtle hover:text-ink hover:bg-surface transition-colors"
            >
              <Upload className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">上传文件</span>
            </button>
          </div>
          <input
            ref={photoRef}
            type="file"
            className="hidden"
            accept="image/*"
            capture="environment"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handlePhotoCapture(f);
              e.target.value = "";
            }}
          />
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
              ? `随便聊聊今天发生的事，或者向${aiNickname || aiName}问起过去的自己...`
              : mode === "note"
              ? "写下一件值得留给未来的事、一个想法或一份心愿..."
              : "输入关键词、年份或人物，查找你留下的真实记录..."
          }
          className="w-full bg-transparent text-sm text-ink placeholder:text-ink-subtle focus:outline-none resize-none leading-relaxed"
        />

        <div className="flex flex-wrap items-center justify-between gap-2 pt-3 mt-1 border-t border-border/60">
          <div className="flex items-center gap-2">
            {mode === "note" ? (
              <>
                <Select value={noteType} onChange={(e) => setNoteType(e.target.value)} className="h-8 text-xs">
                  <option value="episodic">情景记忆</option>
                  <option value="goal">目标与愿望</option>
                  <option value="emotional">情感记忆</option>
                  <option value="semantic">知识与偏好</option>
                  <option value="growth">成长变化</option>
                  <option value="relationship">人物关系</option>
                </Select>
                <Select value={notePrivacy} onChange={(e) => setNotePrivacy(e.target.value)} className="h-8 text-xs">
                  <option value="private">私人（优先本地）</option>
                  <option value="public">公开</option>
                  <option value="highly_sensitive">高度敏感（仅本地）</option>
                </Select>
              </>
            ) : (
              <span className="text-[11px] text-ink-subtle">Ctrl + Enter 快速发送 · 原始记录保存于本机开放账本</span>
            )}
          </div>
          <Button
            variant={mode === "note" ? "warm" : "primary"}
            size="sm"
            onClick={handleSubmit}
            disabled={submitting || !text.trim()}
            data-testid="home-submit"
          >
            <Send className="w-3.5 h-3.5" />
            {mode === "chat" ? "开始聊天" : mode === "note" ? "记下来" : "搜索记忆"}
          </Button>
        </div>

        {/* Inline search hits */}
        {searchResults !== null && (
          <div className="mt-4 pt-4 border-t border-border space-y-2">
            <div className="text-xs font-medium text-ink-muted">找到 {searchResults.length} 条相关记录</div>
            {searchResults.length === 0 ? (
              <div className="text-xs text-ink-subtle py-2">没有检索到与“{text}”匹配的真实记录。</div>
            ) : (
              searchResults.map((r) => (
                <button
                  key={r.memory.memory_id}
                  onClick={() => openDrawer({ kind: "memory", memoryId: r.memory.memory_id })}
                  className="w-full text-left p-3 rounded-xl bg-surface/70 hover:bg-surface transition-colors"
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

      {/* Calm Personal Content Stream OR Gentle First-Day Welcome (Zero fake data) */}
      {isLoading ? (
        <div className="text-center text-xs text-ink-muted py-6">正在轻声翻开你的记忆簿...</div>
      ) : !summary?.has_any_data ? (
        <div className="space-y-4" data-testid="home-empty-guide">
          <div className="rounded-2xl border border-dashed border-border bg-card/60 px-6 py-7 text-center space-y-3">
            <p className="text-sm font-serif text-ink">这里还是崭新的一页，安静地等待你的第一段故事。</p>
            <p className="text-xs text-ink-muted max-w-md mx-auto leading-relaxed">
              你可以直接在上方写下今天的一件事，或者把过去在 ChatGPT 和笔记里留下的记录带进来。
            </p>
            <div className="flex flex-wrap justify-center gap-2.5 pt-2">
              <Button variant="secondary" size="sm" onClick={() => setMode("note")}>
                <PenLine className="w-3.5 h-3.5 text-autumn" />
                写下第一条记忆
              </Button>
              <Button variant="secondary" size="sm" onClick={() => setActivePage("data")}>
                <FileUp className="w-3.5 h-3.5 text-accent" />
                导入 ChatGPT 历史记录
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-8">
          {/* 那年今日 — Autumn Gold Highlight Banner when memories exist, quiet note otherwise */}
          <section className="rounded-2xl border border-autumn/25 bg-gradient-to-r from-autumn-soft/55 via-card to-card p-5 space-y-2.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold text-autumn">
                <Calendar className="w-4 h-4" />
                <span>那年今日</span>
              </div>
              <button
                onClick={() => setActivePage("pastself")}
                className="text-xs text-autumn hover:underline inline-flex items-center gap-1"
              >
                <History className="w-3.5 h-3.5" />
                去看看往日的我
              </button>
            </div>
            {summary.on_this_day.length === 0 ? (
              <p className="text-xs text-ink-muted leading-relaxed">
                往年的今天还没有留白记录。随着时间慢慢积累，每到这一天，{aiNickname || aiName}会把当年此刻的片段轻轻带回到你眼前。
              </p>
            ) : (
              <div className="space-y-2">
                {summary.on_this_day.map((m) => (
                  <button
                    key={m.memory_id}
                    onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                    className="w-full text-left p-3 rounded-xl bg-card/85 border border-border/80 hover:border-autumn/50 transition-colors"
                  >
                    <div className="text-[11px] text-autumn font-medium mb-0.5">{formatDate(m.event_time)}</div>
                    <div className="text-sm text-ink leading-relaxed">{m.content}</div>
                  </button>
                ))}
              </div>
            )}
          </section>

          {/* 最近的故事 (Conversations + Memories combined cleanly, not dense admin grids) */}
          <section className="space-y-3.5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-serif font-semibold text-ink">最近的故事</h2>
              <div className="flex items-center gap-3 text-xs">
                <button onClick={() => setActivePage("chat")} className="text-ink-muted hover:text-accent">
                  全部对话
                </button>
                <button onClick={() => setActivePage("memories")} className="text-accent hover:underline">
                  全部记忆
                </button>
              </div>
            </div>

            <div className="space-y-2.5">
              {summary.recent_memories.slice(0, 4).map((m) => (
                <button
                  key={m.memory_id}
                  onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                  className="w-full text-left p-4 rounded-2xl bg-card border border-border hover:border-accent/45 transition-all flex items-start justify-between gap-3"
                >
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex items-center gap-2">
                      <Badge tone={m.memory_type === "goal" ? "warm" : "accent"}>
                        {MEMORY_TYPE_LABELS[m.memory_type] || m.memory_type}
                      </Badge>
                      <span className="text-[11px] text-ink-subtle">{formatDate(m.event_time)}</span>
                    </div>
                    <p className="text-sm text-ink leading-relaxed line-clamp-2">{m.content}</p>
                  </div>
                  <ArrowUpRight className="w-4 h-4 text-ink-subtle shrink-0 mt-1" />
                </button>
              ))}

              {summary.recent_conversations.slice(0, 2).map((c) => (
                <button
                  key={c.conversation_id}
                  onClick={() => {
                    setActiveConversationId(c.conversation_id);
                    setActivePage("chat");
                  }}
                  className="w-full text-left px-4 py-3 rounded-2xl bg-surface/65 border border-border/80 hover:border-accent/40 transition-colors flex items-center justify-between gap-3"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <MessageSquare className="w-4 h-4 text-accent shrink-0" />
                    <span className="text-sm text-ink truncate">{c.title}</span>
                    <span className="text-[11px] text-ink-subtle shrink-0">{formatDate(c.source_created_at)}</span>
                  </div>
                  <ArrowUpRight className="w-3.5 h-3.5 text-ink-subtle shrink-0" />
                </button>
              ))}
            </div>
          </section>

          {/* 未完成的愿望 */}
          {summary.unfinished_goals.length > 0 && (
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-serif font-semibold text-ink flex items-center gap-1.5">
                  <Target className="w-4 h-4 text-autumn" />
                  <span>未完成的愿望</span>
                </h2>
                <button onClick={() => setActivePage("timeline")} className="text-xs text-ink-muted hover:text-accent">
                  在人生时间轴查看
                </button>
              </div>
              <div className="grid sm:grid-cols-2 gap-3">
                {summary.unfinished_goals.slice(0, 4).map((m) => (
                  <button
                    key={m.memory_id}
                    onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                    className="text-left p-4 rounded-2xl bg-card border border-border hover:border-autumn/45 transition-colors space-y-1.5"
                  >
                    <p className="text-sm text-ink leading-relaxed line-clamp-2">{m.content}</p>
                    <div className="text-[11px] text-ink-subtle">许下于 {formatDate(m.event_time)}</div>
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
