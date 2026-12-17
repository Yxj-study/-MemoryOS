import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, Clock, Compass, Plus, Target, Trash2, TrendingUp } from "lucide-react";
import { apiFetch, type MemoryItem } from "@/lib/api";
import { formatDate, MEMORY_TYPE_LABELS } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, EmptyState, Input, Textarea } from "@/components/ui/primitives";

interface MilestonesResp {
  milestones: Array<{
    milestone_id: string;
    year: number;
    month?: number | null;
    title: string;
    description: string;
    stage: string;
    linked_memory_ids: string[];
  }>;
  life_stages: Array<{
    stage_id: string;
    title: string;
    start_year: number;
    end_year?: number | null;
    description: string;
  }>;
}

export function TimelinePage() {
  const { openDrawer, showToast } = useAppStore();
  const qc = useQueryClient();

  const [selectedYear, setSelectedYear] = useState<string>("all");
  const [filterMode, setFilterMode] = useState<"all" | "goal" | "growth">("all");
  const [showAddMilestone, setShowAddMilestone] = useState(false);
  const [msYear, setMsYear] = useState(String(new Date().getFullYear()));
  const [msMonth, setMsMonth] = useState("");
  const [msTitle, setMsTitle] = useState("");
  const [msStage, setMsStage] = useState("");
  const [msDesc, setMsDesc] = useState("");

  const { data: memories = [] } = useQuery({
    queryKey: ["memories", "timeline-all"],
    queryFn: () => apiFetch<MemoryItem[]>("/api/v1/memories?limit=500"),
  });

  const { data: msData } = useQuery({
    queryKey: ["milestones"],
    queryFn: () => apiFetch<MilestonesResp>("/api/v1/milestones"),
  });

  const years = useMemo(() => {
    const s = new Set<number>();
    memories.forEach((m) => s.add(new Date(m.event_time).getFullYear()));
    (msData?.milestones || []).forEach((ms) => s.add(ms.year));
    return Array.from(s).sort((a, b) => b - a);
  }, [memories, msData]);

  const filteredMems = useMemo(() => {
    return memories.filter((m) => {
      if (selectedYear !== "all" && String(new Date(m.event_time).getFullYear()) !== selectedYear) return false;
      if (filterMode === "goal" && m.memory_type !== "goal") return false;
      if (filterMode === "growth" && m.memory_type !== "growth") return false;
      return true;
    });
  }, [memories, selectedYear, filterMode]);

  const byYearMonth = useMemo(() => {
    const tree: Record<string, Record<string, MemoryItem[]>> = {};
    for (const m of filteredMems) {
      const y = m.event_time.slice(0, 4);
      const ym = m.event_time.slice(0, 7);
      ((tree[y] ||= {})[ym] ||= []).push(m);
    }
    return Object.entries(tree).sort((a, b) => b[0].localeCompare(a[0]));
  }, [filteredMems]);

  const handleAddMilestone = async () => {
    if (!msTitle.trim()) return;
    try {
      await apiFetch("/api/v1/milestones", {
        method: "POST",
        body: JSON.stringify({
          year: Number(msYear) || new Date().getFullYear(),
          month: msMonth ? Number(msMonth) : null,
          title: msTitle.trim(),
          stage: msStage.trim(),
          description: msDesc.trim(),
        }),
      });
      setShowAddMilestone(false);
      setMsTitle("");
      setMsDesc("");
      setMsStage("");
      await qc.invalidateQueries({ queryKey: ["milestones"] });
      showToast("人生里程碑已添加到时间轴", "ok");
    } catch (e) {
      showToast((e as Error).message, "error");
    }
  };

  const handleDeleteMilestone = async (id: string) => {
    await apiFetch(`/api/v1/milestones/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["milestones"] });
  };

  return (
    <div className="max-w-4xl mx-auto px-6 py-8 space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-serif font-semibold text-ink">人生时间轴</h1>
          <p className="text-xs text-ink-muted mt-1">
            像一部不断续写的个人成长纪录片：串联你的里程碑、愿望进展与认知演变（全部来自真实记录）。
          </p>
        </div>
        <Button variant="primary" size="sm" onClick={() => setShowAddMilestone(true)} data-testid="add-milestone-btn">
          <Plus className="w-4 h-4" />
          添加人生里程碑
        </Button>
      </div>

      {/* Year & Lens Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          <button
            onClick={() => setSelectedYear("all")}
            className={`px-3 py-1.5 rounded-full text-xs font-medium transition-colors ${
              selectedYear === "all" ? "bg-accent text-accent-fg" : "bg-surface text-ink-muted hover:text-ink"
            }`}
          >
            全部年份
          </button>
          {years.map((y) => (
            <button
              key={y}
              onClick={() => setSelectedYear(String(y))}
              className={`px-3 py-1.5 rounded-full text-xs font-medium transition-colors ${
                selectedYear === String(y) ? "bg-accent text-accent-fg" : "bg-surface text-ink-muted hover:text-ink"
              }`}
            >
              {y} 年
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          {[
            { id: "all", label: "全部轨迹", icon: Clock },
            { id: "goal", label: "目标与愿望", icon: Target },
            { id: "growth", label: "观点与成长变化", icon: TrendingUp },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilterMode(tab.id as typeof filterMode)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs transition-colors ${
                filterMode === tab.id ? "bg-warm-soft text-warm font-medium" : "text-ink-muted hover:bg-surface"
              }`}
            >
              <tab.icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Life Milestones Strip */}
      {(msData?.milestones || []).length > 0 && (
        <section className="space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-warm flex items-center gap-1.5">
            <Award className="w-4 h-4" />
            人生重要里程碑
          </h2>
          <div className="grid sm:grid-cols-2 gap-3">
            {(msData?.milestones || [])
              .filter((ms) => selectedYear === "all" || String(ms.year) === selectedYear)
              .map((ms) => (
                <Card key={ms.milestone_id} className="p-4 border-warm/25 bg-warm-soft/20 flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <Badge tone="warm">
                        {ms.year}年{ms.month ? `${ms.month}月` : ""}
                      </Badge>
                      {ms.stage && <Badge>{ms.stage}</Badge>}
                    </div>
                    <div className="text-sm font-semibold text-ink">{ms.title}</div>
                    {ms.description && <p className="text-xs text-ink-muted mt-1 leading-relaxed">{ms.description}</p>}
                  </div>
                  <button
                    onClick={() => handleDeleteMilestone(ms.milestone_id)}
                    className="text-ink-subtle hover:text-danger p-1"
                    title="移除里程碑"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </Card>
              ))}
          </div>
        </section>
      )}

      {/* Chronological Documentary Chapters */}
      {byYearMonth.length === 0 ? (
        <EmptyState
          icon={<Compass className="w-5 h-5" />}
          title="时间轴正在等待你的第一段记录"
          description="当你记录日常记忆、导入历史聊天，或添加一个人生里程碑后，这里会按年份与月份展开你的成长档案。"
        />
      ) : (
        <div className="space-y-10">
          {byYearMonth.map(([year, monthsMap]) => (
            <section key={year} className="space-y-5">
              <div className="flex items-center gap-3">
                <span className="text-2xl font-serif font-semibold text-ink">{year}</span>
                <div className="h-px flex-1 bg-border" />
              </div>

              <div className="space-y-6 pl-3 border-l-2 border-border">
                {Object.entries(monthsMap)
                  .sort((a, b) => b[0].localeCompare(a[0]))
                  .map(([ym, items]) => (
                    <div key={ym} className="relative pl-5 space-y-3">
                      <span className="w-2.5 h-2.5 rounded-full bg-accent absolute -left-[6px] top-1.5 ring-4 ring-canvas" />
                      <div className="text-xs font-semibold text-ink-muted">{ym}</div>
                      <div className="space-y-2.5">
                        {items.map((m) => (
                          <Card
                            key={m.memory_id}
                            onClick={() => openDrawer({ kind: "memory", memoryId: m.memory_id })}
                            className="p-4 cursor-pointer hover:border-accent/45 transition-all"
                          >
                            <div className="flex items-center justify-between gap-2 mb-1.5">
                              <div className="flex items-center gap-1.5">
                                <Badge tone={m.memory_type === "goal" || m.memory_type === "growth" ? "warm" : "accent"}>
                                  {MEMORY_TYPE_LABELS[m.memory_type] || m.memory_type}
                                </Badge>
                                {m.linked_memory_ids.length > 0 && <Badge tone="warm">含跨时空关联</Badge>}
                              </div>
                              <span className="text-[11px] text-ink-subtle">{formatDate(m.event_time)}</span>
                            </div>
                            <p className="text-sm text-ink leading-relaxed">{m.content}</p>
                          </Card>
                        ))}
                      </div>
                    </div>
                  ))}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Add Milestone Modal */}
      {showAddMilestone && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6 space-y-4 shadow-soft">
            <h3 className="text-base font-semibold text-ink">添加人生里程碑</h3>
            <div className="grid grid-cols-2 gap-2.5">
              <Input type="number" value={msYear} onChange={(e) => setMsYear(e.target.value)} placeholder="年份，如 2026" />
              <Input type="number" min="1" max="12" value={msMonth} onChange={(e) => setMsMonth(e.target.value)} placeholder="月份（可选）" />
            </div>
            <Input value={msTitle} onChange={(e) => setMsTitle(e.target.value)} placeholder="里程碑标题（如：顺利毕业、开启新项目）" data-testid="milestone-title-input" />
            <Input value={msStage} onChange={(e) => setMsStage(e.target.value)} placeholder="所属人生阶段（可选，如：研究生时期）" />
            <Textarea rows={3} value={msDesc} onChange={(e) => setMsDesc(e.target.value)} placeholder="写下这一刻的背景与意义..." />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowAddMilestone(false)}>取消</Button>
              <Button variant="primary" onClick={handleAddMilestone} data-testid="milestone-submit-btn">添加至时间轴</Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
