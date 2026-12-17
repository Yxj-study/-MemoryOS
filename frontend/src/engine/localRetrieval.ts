/**
 * Offline Client-Side Retrieval (CJK/EN BM25 + Forgetting Curve + Hard Past-Self Temporal Firewall)
 * and Auto Memory Extractor. Works 100% offline with zero server dependencies.
 */

import type { EraSnapshot, MemoryItem } from "@/lib/api";
import type { SyncEnvelopeMemory } from "@/engine/localDb";
import { randomId } from "@/engine/platform";

export interface LocalSearchHit {
  memory: SyncEnvelopeMemory;
  score: number;
  bm25_score: number;
  recency_score: number;
  matched_terms: string[];
}

export function tokenizeCjkEn(text: string): string[] {
  const clean = text.toLowerCase().trim();
  if (!clean) return [];
  const tokens: string[] = [];
  // English/numeric words
  const enWords = clean.match(/[a-z0-9_.-]{2,}/g) || [];
  tokens.push(...enWords);
  // Chinese unigrams + bigrams for robust recall without native Jieba
  const zhRuns = clean.match(/[\u4e00-\u9fff]+/g) || [];
  for (const run of zhRuns) {
    if (run.length === 1) {
      tokens.push(run);
    } else {
      for (let i = 0; i < run.length - 1; i++) {
        tokens.push(run.slice(i, i + 2));
      }
      if (run.length <= 4) tokens.push(run);
    }
  }
  return tokens;
}

/** Strict Past-Self Temporal Firewall: both event_time and known_at MUST be <= asOfTime */
export function passesTemporalFirewall(mem: MemoryItem, asOfTimeIso?: string | null): boolean {
  if (!asOfTimeIso) return true;
  const cutoff = Date.parse(asOfTimeIso);
  if (Number.isNaN(cutoff)) return true;
  const eventTs = Date.parse(mem.event_time || mem.created_at);
  const knownTs = Date.parse(mem.known_at || mem.source_created_at || mem.created_at);
  if (!Number.isNaN(eventTs) && eventTs > cutoff) return false;
  if (!Number.isNaN(knownTs) && knownTs > cutoff) return false;
  return true;
}

export function searchMemoriesLocally(
  memories: SyncEnvelopeMemory[],
  query: string,
  opts?: {
    topK?: number;
    asOfTime?: string | null;
    memoryTypes?: string[] | null;
    privacyLevels?: string[] | null;
  }
): LocalSearchHit[] {
  const topK = opts?.topK ?? 8;
  const qTokens = Array.from(new Set(tokenizeCjkEn(query)));

  const candidates = memories.filter((m) => {
    if (m.deleted || m.status === "deleted" || m.status === "superseded") return false;
    if (!passesTemporalFirewall(m, opts?.asOfTime)) return false;
    if (opts?.memoryTypes?.length && !opts.memoryTypes.includes(m.memory_type)) return false;
    if (opts?.privacyLevels?.length && !opts.privacyLevels.includes(m.privacy_level)) return false;
    return true;
  });

  if (candidates.length === 0) return [];

  // Precompute document term frequencies & document frequency
  const docs = candidates.map((m) => {
    const fullText = `${m.summary || ""} ${m.content} ${(m.tags || []).join(" ")} ${(m.related_entities || []).join(" ")}`;
    const toks = tokenizeCjkEn(fullText);
    const tf = new Map<string, number>();
    for (const t of toks) tf.set(t, (tf.get(t) || 0) + 1);
    return { m, fullText: fullText.toLowerCase(), toks, tf, len: Math.max(1, toks.length) };
  });

  const avgdl = docs.reduce((s, d) => s + d.len, 0) / Math.max(1, docs.length);
  const df = new Map<string, number>();
  for (const t of qTokens) {
    let count = 0;
    for (const d of docs) if (d.tf.has(t)) count++;
    df.set(t, count);
  }

  const N = docs.length;
  const nowMs = Date.now();
  const k1 = 1.5;
  const b = 0.75;

  const hits: LocalSearchHit[] = [];
  for (const d of docs) {
    let bm25 = 0;
    const matched: string[] = [];
    for (const qt of qTokens) {
      const f = d.tf.get(qt) || 0;
      if (f === 0) continue;
      matched.push(qt);
      const docFreq = df.get(qt) || 0;
      const idf = Math.log(1 + (N - docFreq + 0.5) / (docFreq + 0.5));
      bm25 += idf * ((f * (k1 + 1)) / (f + k1 * (1 - b + b * (d.len / Math.max(1, avgdl)))));
    }
    // Substring exact match bonus
    if (query.trim().length >= 2 && d.fullText.includes(query.trim().toLowerCase())) {
      bm25 += 2.2;
    }

    const evTs = Date.parse(d.m.event_time || d.m.created_at);
    const ageDays = Number.isNaN(evTs) ? 30 : Math.max(0, (nowMs - evTs) / 86_400_000);
    const recency = Math.exp(-ageDays / 240);
    const recallBoost = Math.min(0.25, Math.log1p(d.m.recall_count || 0) * 0.08);
    const pinBoost = d.m.pinned ? 0.3 : 0;
    const importanceBoost = (d.m.importance || 0.5) * 0.25;

    const total = qTokens.length === 0 ? recency + importanceBoost + pinBoost : bm25 + recency * 0.15 + recallBoost + pinBoost + importanceBoost * 0.3;
    if (qTokens.length === 0 || bm25 > 0) {
      hits.push({
        memory: d.m,
        score: Number(total.toFixed(4)),
        bm25_score: Number(bm25.toFixed(4)),
        recency_score: Number(recency.toFixed(4)),
        matched_terms: matched,
      });
    }
  }

  hits.sort((a, b) => b.score - a.score);
  return hits.slice(0, topK);
}

export function buildLocalEraSnapshot(
  memories: SyncEnvelopeMemory[],
  cutoffTime: string,
  label?: string,
  startTime?: string | null
): EraSnapshot {
  const startMs = startTime ? Date.parse(startTime) : -Infinity;
  const eligible = memories.filter((m) => {
    if (m.deleted || m.status === "deleted" || m.status === "superseded") return false;
    if (!passesTemporalFirewall(m, cutoffTime)) return false;
    const ev = Date.parse(m.event_time || m.created_at);
    if (!Number.isNaN(startMs) && !Number.isNaN(ev) && ev < startMs) return false;
    return true;
  });

  const wishes = eligible
    .filter((m) => m.memory_type === "goal" || /希望|愿望|目标|想做|计划/.test(m.content))
    .slice(0, 6)
    .map((m) => m.summary || m.content);
  const emotions = eligible
    .filter((m) => m.memory_type === "emotional" || /担心|焦虑|开心|感动|害怕|期待/.test(m.content))
    .slice(0, 5)
    .map((m) => m.summary || m.content);

  const entityCounts = new Map<string, number>();
  const tagCounts = new Map<string, number>();
  for (const m of eligible) {
    for (const e of m.related_entities || []) entityCounts.set(e, (entityCounts.get(e) || 0) + 1);
    for (const t of m.tags || []) tagCounts.set(t, (tagCounts.get(t) || 0) + 1);
  }

  const keyPeople = [...entityCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k]) => k);
  const keyTopics = [...tagCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k]) => k);
  const styleSamples = eligible.slice(0, 4).map((m) => m.content.slice(0, 120));

  const yearStr = cutoffTime.slice(0, 4);
  const resolvedLabel = label?.trim() || `${yearStr}年的自己`;
  const summary =
    eligible.length === 0
      ? `在 ${cutoffTime.slice(0, 10)} 及以前暂无本地历史记录。`
      : `基于 ${cutoffTime.slice(0, 10)} 及以前的 ${eligible.length} 条真实本地记录生成（已严格阻断之后年份的信息）。`;

  return {
    snapshot_id: randomId("snap"),
    label: resolvedLabel,
    cutoff_time: cutoffTime,
    start_time: startTime || null,
    created_at: new Date().toISOString(),
    memory_count: eligible.length,
    wishes_and_goals: wishes,
    worries_and_emotions: emotions,
    key_topics: keyTopics,
    key_people: keyPeople,
    style_samples: styleSamples,
    summary,
    source_memory_ids: eligible.slice(0, 40).map((m) => m.memory_id),
  };
}

const CHITCHAT_ONLY = /^(你好|您好|嗨|哈喽|hello|hi|早安|晚安|谢谢|感谢|好的|嗯|嗯嗯|收到|拜拜|再见|哈哈|ok|thanks)[呀啊呢吗吧！!。,.，\s]*$/i;

export function extractLocalMemoryCandidates(
  text: string,
  privacyLevel: "public" | "private" | "highly_sensitive" = "private",
  sourceId?: string
): SyncEnvelopeMemory[] {
  const cleaned = text.trim();
  if (cleaned.length < 6) return [];

  // Filter pure chitchat (including multi-clause chitchat like "你好呀，谢谢！")
  const clauses = cleaned.split(/[，,。！？!?\s]+/).filter(Boolean);
  if (clauses.length > 0 && clauses.every((c) => CHITCHAT_ONLY.test(c))) {
    return [];
  }

  // Filter pure retrieval / conversational questions (even without trailing "?")
  const looksLikeQuestion =
    /[？?]$/.test(cleaned) ||
    /(什么模型|用的什么|你是谁|你能做什么|叫什么名字|什么时候|为什么|哪里|哪些|记得吗|有没有|怎么用|可以吗|行不行)/.test(cleaned) ||
    /(吗|呢|么)[。!！]?$/.test(cleaned);
  const hasPersonalDeclaration = /(我叫|我是|我在|我希望|我计划|我打算|我喜欢|我决定|我今天|我昨天|我的目标|我的导师|我的朋友|我觉得|我担心)/.test(
    cleaned
  );
  if (looksLikeQuestion && !hasPersonalDeclaration) {
    return [];
  }

  const now = new Date().toISOString();
  let memoryType = "episodic";
  let importance = 0.65;
  let reason = "用户陈述：记录了具有保留价值的个人经历";

  if (/(希望|愿望|目标|计划|打算|梦想|想要)/.test(cleaned)) {
    memoryType = "goal";
    importance = 0.85;
    reason = "用户陈述：包含个人长期目标或愿望";
  } else if (/(喜欢|习惯|偏好|我叫|我在|我是|研究方向|专业|工作)/.test(cleaned)) {
    memoryType = "semantic";
    importance = 0.8;
    reason = "用户陈述：包含个人背景信息或稳定偏好";
  } else if (/(担心|焦虑|开心|难过|压力|感动|迷茫|释怀)/.test(cleaned)) {
    memoryType = "emotional";
    importance = 0.72;
    reason = "用户陈述：主动表达的情绪与内心感受";
  } else if (/(导师|朋友|家人|父母|同事|同学)/.test(cleaned)) {
    memoryType = "relationship";
    importance = 0.78;
    reason = "用户陈述：涉及重要人物关系";
  }

  return [
    {
      memory_id: randomId("mem"),
      memory_type: memoryType,
      content: cleaned,
      summary: cleaned.slice(0, 120),
      created_at: now,
      event_time: now,
      updated_at: now,
      source_created_at: now,
      imported_at: now,
      known_at: now,
      valid_from: now,
      valid_to: null,
      importance,
      confidence: 0.9,
      origin_kind: "user_stated",
      status: "active",
      privacy_level: privacyLevel,
      source_id: sourceId || null,
      source_quote: cleaned.slice(0, 160),
      related_entities: [],
      tags: ["local_capture"],
      version: 1,
      supersedes_id: null,
      linked_memory_ids: [],
      pinned: false,
      recall_count: 0,
      extraction_reason: reason,
      subject_scope: "self",
      sync_status: "pending",
    },
  ];
}
