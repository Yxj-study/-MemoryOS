import { useState } from "react";
import { Calendar, HeartHandshake, History, Network } from "lucide-react";
import { PastSelfPage } from "@/pages/PastSelfPage";
import { TimelinePage } from "@/pages/TimelinePage";
import { SharedMemoriesPage } from "@/pages/SharedMemoriesPage";
import { GraphPage } from "@/pages/GraphPage";

type TimeTab = "pastself" | "timeline" | "shared" | "graph";

const TABS: Array<{ id: TimeTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "pastself", label: "往日的我", icon: History },
  { id: "timeline", label: "时间轴", icon: Calendar },
  { id: "shared", label: "共同记忆", icon: HeartHandshake },
  { id: "graph", label: "星图", icon: Network },
];

export function MobileTimeHubPage() {
  const [tab, setTab] = useState<TimeTab>("pastself");

  return (
    <div className="flex flex-col min-h-full" data-testid="mobile-time-hub">
      <div className="sticky top-0 z-20 bg-canvas/95 backdrop-blur-md border-b border-border px-3 py-2.5">
        <div className="grid grid-cols-4 gap-1.5 bg-surface p-1 rounded-2xl border border-border/70">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                data-testid={`time-tab-${t.id}`}
                className={`py-1.5 px-1 rounded-xl text-[11px] font-medium flex items-center justify-center gap-1 transition-all ${
                  active ? "bg-card text-accent shadow-card" : "text-ink-muted hover:text-ink"
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{t.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex-1">
        {tab === "pastself" && <PastSelfPage />}
        {tab === "timeline" && <TimelinePage />}
        {tab === "shared" && <SharedMemoriesPage />}
        {tab === "graph" && <GraphPage />}
      </div>
    </div>
  );
}
