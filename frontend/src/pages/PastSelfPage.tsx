import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { History, Mail, Send, ShieldAlert, Sparkles, Target } from "lucide-react";
import { apiFetch, type EraSnapshot, type MemoryItem } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, Input, Select, Textarea } from "@/components/ui/primitives";
import { MarkdownView } from "@/components/MarkdownView";

interface PastChatEntry {
  question: string;
  reply: string;
  provider: string;
  model: string;
  retrieved: Array<{ memory: MemoryItem; score: number }>;
}

export function PastSelfPage() {
  const { openDrawer, showToast } = useAppStore();
  const qc = useQueryClient();

  const currentYear = new Date().getFullYear();
  const [selectedYear, setSelectedYear] = useState(currentYear);
  const [customDate, setCustomDate] = useState(`${currentYear}-12-31`);
  const [eraLabel, setEraLabel] = useState(`${currentYear}年的我`);
  const [activeSnapshot, setActiveSnapshot] = useState<EraSnapshot | null>(null);
  const [question, setQuestion] = useState("");
  const [chatHistory, setChatHistory] = useState<PastChatEntry[]>([]);
  const [loading, setLoading] = useState(false);

  // Cross-time reply modal state
  const [replyOpen, setReplyOpen] = useState(false);
  const [replyTargetId, setReplyTargetId] = useState("");
  const [replyContent, setReplyContent] = useState("");

  const { data: allMemories = [] } = useQuery({
    queryKey: ["memories", "pastself-picker"],
    queryFn: () => apiFetch<MemoryItem[]>("/api/v1/memories?limit=500"),
  });

  const { data: snapshots = [] } = useQuery({
    queryKey: ["past-snapshots"],
    queryFn: () => apiFetch<EraSnapshot[]>("/api/v1/past-self/snapshots"),
  });

  const yearBounds = useMemo(() => {
    const yrs = allMemories.map((m) => new Date(m.event_time).getFullYear());
    const minY = yrs.length ? Math.min(...yrs, currentYear - 2) : currentYear - 5;
    const maxY = Math.max(...yrs, currentYear);
    return { minY, maxY };
  }, [allMemories, currentYear]);

  const cutoffIso = `${customDate}T23:59:59+00:00`;

  const eligiblePastMemories = useMemo(() => {
    const cutoff = new Date(cutoffIso).getTime();
    return allMemories.filter((m) => new Date(m.known_at).getTime() <= cutoff && new Date(m.event_time).getTime() <= cutoff);
  }, [allMemories, cutoffIso]);

  const handleYearSlide = (yr: number) => {
    setSelectedYear(yr);
    setCustomDate(`${yr}-12-31`);
    setEraLabel(`${yr}年的我`);
  };

  const handleBuildSnapshot = async () => {
    setLoading(true);
    try {
      const snap = await apiFetch<EraSnapshot>("/api/v1/past-self/snapshot", {
        method: "POST",
        body: JSON.stringify({ cutoff_time: cutoffIso, label: eraLabel || `${selectedYear}年的我` }),
      });
      setActiveSnapshot(snap);
      await qc.invalidateQueries({ queryKey: ["past-snapshots"] });
      showToast(`已封存「${snap.label}」历史快照（共 ${snap.memory_count} 条当时记录）`, "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setLoading(false);
    }
  };

  const handleAskPastSelf = async () => {
    if (!question.trim() || loading) return;
    const q = question.trim();
    setQuestion("");
    setLoading(true);
    try {
      const res = await apiFetch<{
        snapshot: EraSnapshot;
        reply: string;
        provider: string;
        model: string;
        retrieved_memories: Array<{ memory: MemoryItem; score: number }>;
      }>("/api/v1/past-self/chat", {
        method: "POST",
        body: JSON.stringify({
          question: q,
          cutoff_time: cutoffIso,
          label: eraLabel || `${selectedYear}年的我`,
        }),
      });
      setActiveSnapshot(res.snapshot);
      setChatHistory((prev) => [
        ...prev,
        {
          question: q,
          reply: res.reply,
          provider: res.provider,
          model: res.model,
          retrieved: res.retrieved_memories || [],
        },
      ]);
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setLoading(false);
    }
  };

  const handleSendCrossTimeReply = async () => {
    if (!replyTargetId || !replyContent.trim()) return;
    try {
      await apiFetch("/api/v1/past-self/reply", {
        method: "POST",
        body: JSON.stringify({
          past_memory_id: replyTargetId,
          reply_content: replyContent.trim(),
        }),
      });
      setReplyOpen(false);
      setReplyContent("");
      await qc.invalidateQueries({ queryKey: ["memories"] });
      showToast("跨时空回信已记录为成长记忆（严格与历史快照单向隔离）", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-6">
      {/* Time-Capsule Header */}
      <div className="rounded-3xl p-6 border border-warm/25 bg-gradient-to-br from-warm-soft/50 via-card to-card space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-warm">
              <History className="w-4 h-4" />
              <span>往日的我 · 时间胶囊独立空间</span>
            </div>
            <h1 className="text-2xl font-serif font-semibold text-ink">
              如果能和 {selectedYear} 年的自己聊聊天，你想说什么？
            </h1>
            <p className="text-xs text-ink-muted max-w-2xl leading-relaxed">
              严格调用时间防火墙（known_at ≤ 截止日 且 event_time ≤ 截止日）。历史人格仅基于截至该日期的真实记录构建，为 AI 模拟而非真实意识，绝不虚构记忆，也不会泄漏任何未来信息。
            </p>
          </div>
          <Button
            variant="warm"
            size="sm"
            onClick={() => {
              setReplyTargetId(eligiblePastMemories[0]?.memory_id || "");
              setReplyOpen(true);
            }}
            disabled={eligiblePastMemories.length === 0}
            data-testid="open-crosstime-reply"
          >
            <Mail className="w-4 h-4" />
            写一封跨时空回信
          </Button>
        </div>

        {/* Year Slider & Cutoff Controls */}
        <div className="grid md:grid-cols-12 gap-4 items-end pt-2">
          <div className="md:col-span-5 space-y-1.5">
            <div className="flex justify-between text-xs text-ink-muted">
              <span>时间滑块：{selectedYear} 年</span>
              <span>可选范围 {yearBounds.minY} — {yearBounds.maxY}</span>
            </div>
            <input
              type="range"
              min={yearBounds.minY}
              max={yearBounds.maxY}
              value={selectedYear}
              onChange={(e) => handleYearSlide(Number(e.target.value))}
              className="w-full accent-[var(--warm)]"
            />
          </div>
          <div className="md:col-span-3 space-y-1">
            <label className="text-[11px] text-ink-muted">精确截止日期</label>
            <Input
              type="date"
              value={customDate}
              onChange={(e) => {
                setCustomDate(e.target.value);
                const y = Number(e.target.value.slice(0, 4));
                if (y) {
                  setSelectedYear(y);
                  setEraLabel(`${y}年的我`);
                }
              }}
            />
          </div>
          <div className="md:col-span-2 space-y-1">
            <label className="text-[11px] text-ink-muted">时代标签</label>
            <Input value={eraLabel} onChange={(e) => setEraLabel(e.target.value)} />
          </div>
          <div className="md:col-span-2">
            <Button variant="primary" className="w-full justify-center" onClick={handleBuildSnapshot} disabled={loading} data-testid="build-snapshot-btn">
              生成快照
            </Button>
          </div>
        </div>
      </div>

      {/* Snapshot & Historical Chat Split */}
      <div className="grid lg:grid-cols-12 gap-6">
        {/* Left: Historical Persona Snapshot */}
        <div className="lg:col-span-5 space-y-4">
          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink">历史人格快照</h2>
              <Badge tone="warm">
                {activeSnapshot ? `${activeSnapshot.memory_count} 条当时记录` : `${eligiblePastMemories.length} 条可用`}
              </Badge>
            </div>

            {activeSnapshot ? (
              <div className="space-y-4 text-xs" data-testid="era-snapshot-card">
                <p className="text-ink-muted leading-relaxed">{activeSnapshot.summary}</p>

                {activeSnapshot.wishes_and_goals.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="font-medium text-warm flex items-center gap-1">
                      <Target className="w-3.5 h-3.5" /> 当年的愿望与计划
                    </div>
                    <ul className="space-y-1.5">
                      {activeSnapshot.wishes_and_goals.slice(0, 5).map((w, i) => (
                        <li key={i} className="p-2.5 rounded-xl bg-surface text-ink leading-relaxed">
                          {w}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {activeSnapshot.key_topics.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="font-medium text-ink-muted">当年关注主题</div>
                    <div className="flex flex-wrap gap-1.5">
                      {activeSnapshot.key_topics.map((t) => <Badge key={t}>{t}</Badge>)}
                    </div>
                  </div>
                )}

                {activeSnapshot.style_samples.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="font-medium text-ink-muted">当年的真实表达片段</div>
                    <div className="space-y-1.5">
                      {activeSnapshot.style_samples.slice(0, 3).map((s, i) => (
                        <blockquote key={i} className="border-l-2 border-warm pl-2.5 text-ink-muted italic">
                          “{s}”
                        </blockquote>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-ink-muted leading-relaxed">
                点击上方「生成快照」或在右侧直接提问，系统将基于截至 {customDate} 的真实记录即时封存「{eraLabel}」的只读人格快照。
              </p>
            )}
          </Card>

          {snapshots.length > 0 && (
            <Card className="p-4 space-y-2">
              <div className="text-xs font-medium text-ink-muted">已保存的时代快照（{snapshots.length}）</div>
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {snapshots.map((s) => (
                  <button
                    key={s.snapshot_id}
                    onClick={() => {
                      setActiveSnapshot(s);
                      setEraLabel(s.label);
                      setCustomDate(s.cutoff_time.slice(0, 10));
                    }}
                    className="w-full text-left px-3 py-2 rounded-xl hover:bg-surface text-xs flex items-center justify-between"
                  >
                    <span className="font-medium text-ink">{s.label}</span>
                    <span className="text-ink-subtle">{formatDate(s.cutoff_time)} · {s.memory_count}条</span>
                  </button>
                ))}
              </div>
            </Card>
          )}
        </div>

        {/* Right: Historical Conversation Window */}
        <Card className="lg:col-span-7 flex flex-col min-h-[480px]">
          <div className="px-4 py-3 border-b border-border flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs text-warm font-medium">
              <Sparkles className="w-3.5 h-3.5" />
              <span>正在对话：{eraLabel}（认知截止 {customDate}）</span>
            </div>
            <Badge tone="neutral">
              <ShieldAlert className="w-3 h-3" />
              AI 历史模拟 · 零未来泄漏
            </Badge>
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-5">
            {chatHistory.length === 0 && (
              <div className="text-center py-14 space-y-3">
                <p className="text-sm font-serif text-ink">向「{eraLabel}」发问</p>
                <div className="flex flex-wrap justify-center gap-2">
                  {["你现在最大的愿望是什么？", "你最近最担心什么？", "你打算接下来做什么项目？"].map((q) => (
                    <button
                      key={q}
                      onClick={() => setQuestion(q)}
                      className="text-xs px-3 py-1.5 rounded-full bg-surface hover:bg-warm-soft hover:text-warm transition-colors text-ink-muted"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {chatHistory.map((item, idx) => (
              <div key={idx} className="space-y-3">
                <div className="flex justify-end">
                  <div className="bg-warm text-white rounded-2xl px-4 py-2.5 text-sm max-w-[80%]">
                    {item.question}
                  </div>
                </div>
                <div className="space-y-2">
                  <div className="bg-surface border border-border rounded-2xl px-4 py-3 text-sm max-w-[88%]">
                    <MarkdownView content={item.reply} />
                  </div>
                  {item.retrieved.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 items-center">
                      <span className="text-[11px] text-ink-subtle">历史出处：</span>
                      {item.retrieved.map((r) => (
                        <button
                          key={r.memory.memory_id}
                          onClick={() => openDrawer({ kind: "memory", memoryId: r.memory.memory_id })}
                          className="text-[11px] px-2.5 py-0.5 rounded-full bg-card border border-border hover:border-warm text-ink-muted hover:text-warm transition-colors"
                        >
                          {formatDate(r.memory.event_time)} · {r.memory.memory_id}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="p-3 border-t border-border flex gap-2">
            <Input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAskPastSelf()}
              placeholder={`问问 ${eraLabel}...`}
              data-testid="pastself-question-input"
            />
            <Button variant="warm" onClick={handleAskPastSelf} disabled={loading || !question.trim()} data-testid="pastself-send-btn" className="shrink-0 whitespace-nowrap">
              <Send className="w-4 h-4" />
              发送
            </Button>
          </div>
        </Card>
      </div>

      {/* Cross-Time Reply Modal */}
      {replyOpen && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <Card className="w-full max-w-lg p-6 space-y-4 shadow-soft">
            <h3 className="text-base font-serif font-semibold text-ink">给过去自己的跨时空回信</h3>
            <p className="text-xs text-ink-muted">
              选择一条当年的愿望或记忆，告诉当时的自己这些愿望实现了多少。回信会沉淀为当下的「成长记忆」并关联原记录，但绝不会泄漏回过去的时间快照。
            </p>
            <div className="space-y-1.5">
              <label className="text-xs text-ink-muted">选择要回应的历史记忆</label>
              <Select value={replyTargetId} onChange={(e) => setReplyTargetId(e.target.value)} className="w-full">
                {eligiblePastMemories.map((m) => (
                  <option key={m.memory_id} value={m.memory_id}>
                    [{formatDate(m.event_time)}] {m.content.slice(0, 42)}
                  </option>
                ))}
              </Select>
            </div>
            <Textarea
              rows={4}
              value={replyContent}
              onChange={(e) => setReplyContent(e.target.value)}
              placeholder="写下你的回信，例如：你当时担心的事已经顺利走过来了，那个小机器人也在一点点成形..."
            />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setReplyOpen(false)}>取消</Button>
              <Button variant="warm" onClick={handleSendCrossTimeReply}>寄出并存档</Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
