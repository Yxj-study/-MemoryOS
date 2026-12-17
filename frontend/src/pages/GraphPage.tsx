import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import * as d3 from "d3";
import { Network, RotateCcw, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { Badge, Button, Card, EmptyState, Input, Select } from "@/components/ui/primitives";

interface GraphNode extends d3.SimulationNodeDatum {
  id: string;
  label: string;
  category: string;
  weight: number;
  memory_ids: string[];
  detail: string;
}

interface GraphEdge extends d3.SimulationLinkDatum<GraphNode> {
  source: string | GraphNode;
  target: string | GraphNode;
  label: string;
  relation_type: string;
}

interface GraphPayload {
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_memories: number;
  total_relations: number;
}

const CAT_META: Record<string, { label: string; color: string }> = {
  person: { label: "人物", color: "#2c6d6a" },
  event: { label: "事件", color: "#5e7f91" },
  time: { label: "时间", color: "#a67145" },
  goal: { label: "目标与愿望", color: "#b78343" },
  project: { label: "项目与主题", color: "#4e8a73" },
  opinion: { label: "情感与观点", color: "#9c6270" },
};

export function GraphPage() {
  const { openDrawer } = useAppStore();
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [searchQ, setSearchQ] = useState("");
  const [catFilter, setCatFilter] = useState("all");
  const [maxNodes, setMaxNodes] = useState(160);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["knowledge-graph", maxNodes],
    queryFn: () => apiFetch<GraphPayload>(`/api/v1/graph?max_nodes=${maxNodes}`),
  });

  const filtered = useMemo(() => {
    if (!data) return { nodes: [] as GraphNode[], edges: [] as GraphEdge[] };
    const q = searchQ.trim().toLowerCase();
    const nodes = data.nodes
      .filter((n) => (catFilter === "all" || n.category === catFilter))
      .filter((n) => !q || n.label.toLowerCase().includes(q) || n.detail.toLowerCase().includes(q))
      .map((n) => ({ ...n }));
    const idSet = new Set(nodes.map((n) => n.id));
    const edges = data.edges
      .filter((e) => idSet.has(String(e.source)) && idSet.has(String(e.target)))
      .map((e) => ({ ...e }));
    return { nodes, edges };
  }, [data, catFilter, searchQ]);

  useEffect(() => {
    const svgEl = svgRef.current;
    if (!svgEl || filtered.nodes.length === 0) return;

    const width = svgEl.clientWidth || 920;
    const height = svgEl.clientHeight || 540;
    const svg = d3.select(svgEl);
    svg.selectAll("*").remove();

    const g = svg.append("g");
    const zoom = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.25, 3.5])
      .on("zoom", (event) => {
        g.attr("transform", event.transform.toString());
      });
    svg.call(zoom);

    const simulation = d3
      .forceSimulation<GraphNode>(filtered.nodes)
      .force(
        "link",
        d3
          .forceLink<GraphNode, GraphEdge>(filtered.edges)
          .id((d) => d.id)
          .distance(84)
      )
      .force("charge", d3.forceManyBody().strength(-210))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collide", d3.forceCollide<GraphNode>().radius((d) => 16 + d.weight * 2.5));

    const link = g
      .append("g")
      .attr("stroke", "currentColor")
      .attr("stroke-opacity", 0.22)
      .selectAll("line")
      .data(filtered.edges)
      .join("line")
      .attr("stroke-width", 1.2);

    const node = g
      .append("g")
      .selectAll<SVGGElement, GraphNode>("g")
      .data(filtered.nodes)
      .join("g")
      .style("cursor", "pointer")
      .on("click", (_, d) => {
        if (d.id.startsWith("mem:") && d.memory_ids[0]) {
          openDrawer({ kind: "memory", memoryId: d.memory_ids[0] });
        } else {
          openDrawer({
            kind: "graph-node",
            title: d.label,
            category: CAT_META[d.category]?.label || d.category,
            detail: d.detail,
            memoryIds: d.memory_ids,
          });
        }
      })
      .call(
        d3
          .drag<SVGGElement, GraphNode>()
          .on("start", (event, d) => {
            if (!event.active) simulation.alphaTarget(0.25).restart();
            d.fx = d.x;
            d.fy = d.y;
          })
          .on("drag", (event, d) => {
            d.fx = event.x;
            d.fy = event.y;
          })
          .on("end", (event, d) => {
            if (!event.active) simulation.alphaTarget(0);
            d.fx = null;
            d.fy = null;
          })
      );

    node
      .append("circle")
      .attr("r", (d) => Math.min(18, 6 + d.weight * 1.8))
      .attr("fill", (d) => CAT_META[d.category]?.color || "#5f6863")
      .attr("fill-opacity", 0.88)
      .attr("stroke", "var(--card)")
      .attr("stroke-width", 1.8);

    node
      .append("text")
      .text((d) => (d.label.length > 14 ? `${d.label.slice(0, 14)}…` : d.label))
      .attr("x", 12)
      .attr("y", 4)
      .attr("font-size", "11px")
      .attr("fill", "var(--ink)")
      .style("pointer-events", "none");

    simulation.on("tick", () => {
      link
        .attr("x1", (d) => (d.source as GraphNode).x ?? 0)
        .attr("y1", (d) => (d.source as GraphNode).y ?? 0)
        .attr("x2", (d) => (d.target as GraphNode).x ?? 0)
        .attr("y2", (d) => (d.target as GraphNode).y ?? 0);

      node.attr("transform", (d) => `translate(${d.x ?? 0},${d.y ?? 0})`);
    });

    return () => {
      simulation.stop();
    };
  }, [filtered, openDrawer]);

  return (
    <div className="h-screen flex flex-col px-6 py-6 gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-serif font-semibold text-ink">记忆星图</h1>
          <p className="text-xs text-ink-muted mt-0.5">
            拖拽节点、滚轮缩放，点击任意星点即可在右侧展开详情与关联记忆（共 {data?.nodes.length || 0} 个节点 / {data?.edges.length || 0} 条连接）。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative w-48">
            <Search className="w-3.5 h-3.5 text-ink-subtle absolute left-2.5 top-2.5" />
            <Input
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              placeholder="筛选节点..."
              className="pl-8 h-8 text-xs"
            />
          </div>
          <Select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="h-8 text-xs">
            <option value="all">全部类别</option>
            {Object.entries(CAT_META).map(([k, v]) => (
              <option key={k} value={k}>{v.label}</option>
            ))}
          </Select>
          <Select value={String(maxNodes)} onChange={(e) => setMaxNodes(Number(e.target.value))} className="h-8 text-xs">
            <option value="80">性能模式 (80节点)</option>
            <option value="160">均衡模式 (160节点)</option>
            <option value="320">全景模式 (320节点)</option>
          </Select>
          <Button variant="secondary" size="sm" onClick={() => refetch()}>
            <RotateCcw className="w-3.5 h-3.5" />
            刷新
          </Button>
        </div>
      </div>

      {/* Category Legend */}
      <div className="flex flex-wrap gap-2">
        {Object.entries(CAT_META).map(([k, v]) => (
          <button key={k} onClick={() => setCatFilter(catFilter === k ? "all" : k)}>
            <Badge tone={catFilter === k ? "accent" : "neutral"}>
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: v.color }} />
              {v.label}
            </Badge>
          </button>
        ))}
      </div>

      {/* Interactive SVG Canvas */}
      <Card className="flex-1 overflow-hidden relative min-h-[420px]">
        {isLoading ? (
          <div className="h-full flex items-center justify-center text-xs text-ink-muted">正在编织记忆星图...</div>
        ) : filtered.nodes.length === 0 ? (
          <div className="h-full flex items-center justify-center p-6">
            <EmptyState
              icon={<Network className="w-5 h-5" />}
              title="星图尚未点亮"
              description="记录几条记忆或导入历史对话后，人物、年份、愿望与项目之间的关联会在这里自动浮现。"
            />
          </div>
        ) : (
          <svg ref={svgRef} className="w-full h-full text-ink" data-testid="graph-svg" />
        )}
      </Card>
    </div>
  );
}
