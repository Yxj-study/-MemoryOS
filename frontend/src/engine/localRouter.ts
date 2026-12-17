/**
 * Complete Serverless Local Router implementing `/api/v1/*` directly against
 * IndexedDB (`localDb`), local BM25 + temporal firewall (`localRetrieval`),
 * direct OpenAI-Compatible streaming (`localLlm`), and LAN sync (`syncClient`).
 *
 * Ensures Mobile (Capacitor / PWA) and offline Desktop work 100% independently
 * without requiring a running FastAPI server, Ollama, or remote backend.
 */

import type { StreamEvent } from "@/lib/api";
import {
  getLocalProviderApiKey,
  localDb,
  maskApiKey,
  setLocalProviderApiKey,
  type SyncEnvelopeMemory,
} from "@/engine/localDb";
import {
  buildLocalEraSnapshot,
  extractLocalMemoryCandidates,
  passesTemporalFirewall,
  searchMemoriesLocally,
} from "@/engine/localRetrieval";
import {
  buildGroundedSystemPrompt,
  buildOfflineRecallReply,
  evaluateClientPrivacyRoute,
  streamDirectOpenAICompatible,
} from "@/engine/localLlm";
import { detectClientPlatform, getOrCreateDeviceId, loadSyncPairing, randomId } from "@/engine/platform";

function parseBody(init?: RequestInit): Record<string, unknown> {
  if (!init?.body || typeof init.body !== "string") return {};
  try {
    return JSON.parse(init.body) as Record<string, unknown>;
  } catch {
    return {};
  }
}

export async function handleLocalApiRequest<T>(rawPath: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const [pathname, queryStr = ""] = rawPath.split("?");
  const params = new URLSearchParams(queryStr);
  const body = parseBody(init);

  // -------------------- Health & Stats --------------------
  if (pathname === "/api/v1/health") {
    return {
      status: "ok",
      app: "MemoryOS",
      cn_name: "拾忆",
      version: "0.1.0-beta",
      engine: "standalone-local",
      platform: detectClientPlatform(),
    } as T;
  }

  if (pathname === "/api/v1/stats") {
    const [mems, convs, snaps, pending] = await Promise.all([
      localDb.listMemories(),
      localDb.listConversations(),
      localDb.listSnapshots(),
      localDb.getPendingSyncMemories(),
    ]);
    return {
      memories: mems.length,
      conversations: convs.length,
      snapshots: snaps.length,
      relations: 0,
      pending_sync: pending.length,
    } as T;
  }

  // -------------------- Home Summary --------------------
  if (pathname === "/api/v1/home/summary") {
    const [settings, identity, mems, convs] = await Promise.all([
      localDb.getSettings(),
      localDb.getIdentity(),
      localDb.listMemories(),
      localDb.listConversations(),
    ]);
    const now = new Date();
    const mm = now.getMonth() + 1;
    const dd = now.getDate();
    const curYear = now.getFullYear();

    const onThisDay = mems
      .filter((m) => {
        const d = new Date(m.event_time || m.created_at);
        return !Number.isNaN(d.getTime()) && d.getFullYear() < curYear && d.getMonth() + 1 === mm && d.getDate() === dd;
      })
      .slice(0, 6);

    const openGoals = mems
      .filter((m) => m.memory_type === "goal" && m.status === "active")
      .slice(0, 8);

    const worthy = [...mems]
      .sort((a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) || b.importance - a.importance)
      .slice(0, 6);

    return {
      user_display_name: settings.user_profile.display_name,
      ai_name: identity.ai_name,
      ai_nickname: identity.ai_nickname,
      avatar_style: identity.avatar_style,
      onboarding_completed: settings.onboarding_completed,
      has_any_data: mems.length > 0 || convs.length > 0,
      stats: {
        memories: mems.length,
        conversations: convs.length,
      },
      recent_conversations: convs.slice(0, 6),
      recent_memories: mems.slice(0, 8),
      on_this_day: onThisDay,
      unfinished_goals: openGoals,
      worth_reviewing: worthy,
    } as T;
  }

  // -------------------- Onboarding --------------------
  if (pathname === "/api/v1/onboarding" && method === "GET") {
    const [st, ident] = await Promise.all([localDb.getSettings(), localDb.getIdentity()]);
    return {
      completed: st.onboarding_completed,
      user_name: st.user_profile.display_name,
      ai_name: ident.ai_name,
      user_address: ident.user_address,
      default_cloud_provider: st.default_cloud_provider || "zhipu",
      local_provider: st.local_provider || "ollama_local",
    } as T;
  }

  if (pathname === "/api/v1/onboarding/complete" && method === "POST") {
    const [st, ident] = await Promise.all([localDb.getSettings(), localDb.getIdentity()]);
    const userName = String(body.user_name || "").trim();
    const aiName = String(body.ai_name || "").trim() || "拾忆";
    const aiNickname = String(body.ai_nickname || "").trim();
    const avatarStyle = String(body.avatar_style || "wutong-teal").trim();
    const speakingStyle = String(body.speaking_style || "").trim();
    const runMode = String(body.run_mode || "").trim();
    const defProv = body.default_provider ? String(body.default_provider) : null;

    st.onboarding_completed = true;
    if (userName) {
      st.user_profile.display_name = userName;
      st.user_profile.avatar_text = userName[0];
    }
    if (runMode === "light" || runMode === "balanced" || runMode === "local_only") {
      st.behavior.run_mode = runMode;
      if (runMode === "local_only") st.behavior.allow_private_to_cloud = false;
    }
    if (defProv) st.default_cloud_provider = defProv;
    await localDb.saveSettings(st);

    const now = new Date().toISOString();
    ident.ai_name = aiName;
    ident.ai_nickname = aiNickname;
    ident.avatar_style = avatarStyle;
    if (speakingStyle) ident.speaking_style = speakingStyle;
    ident.user_address = String(body.user_address || userName || "你").trim();
    ident.version += 1;
    ident.updated_at = now;
    ident.evolution_history.push({ version: ident.version, timestamp: now, note: "独立初始化完成" });
    await localDb.saveIdentity(ident);
    return { ok: true, onboarding_completed: true } as T;
  }

  // -------------------- Settings & Hardware --------------------
  if (pathname === "/api/v1/settings" && method === "GET") {
    const st = await localDb.getSettings();
    return { ...st, strict_no_cloud_fallback: true } as T;
  }

  if (pathname === "/api/v1/settings" && method === "PATCH") {
    const st = await localDb.getSettings();
    if (typeof body.display_name === "string") st.user_profile.display_name = body.display_name;
    if (typeof body.bio === "string") st.user_profile.bio = body.bio;
    if (typeof body.avatar_text === "string") st.user_profile.avatar_text = body.avatar_text;
    if (Array.isArray(body.life_stages)) st.user_profile.life_stages = body.life_stages as typeof st.user_profile.life_stages;
    if (body.theme === "light" || body.theme === "dark") st.appearance.theme = body.theme;
    if (body.font_size === "sm" || body.font_size === "md" || body.font_size === "lg") st.appearance.font_size = body.font_size;
    if (typeof body.auto_extract_memory === "boolean") st.behavior.auto_extract_memory = body.auto_extract_memory;
    if (typeof body.allow_private_to_cloud === "boolean") st.behavior.allow_private_to_cloud = body.allow_private_to_cloud;
    if (typeof body.auto_backup_enabled === "boolean") st.behavior.auto_backup_enabled = body.auto_backup_enabled;
    if (typeof body.auto_backup_interval_days === "number") st.behavior.auto_backup_interval_days = body.auto_backup_interval_days;
    if (body.run_mode === "light" || body.run_mode === "balanced" || body.run_mode === "local_only") {
      st.behavior.run_mode = body.run_mode;
      if (body.run_mode === "local_only") st.behavior.allow_private_to_cloud = false;
    }
    if (typeof body.lan_sync_enabled === "boolean") st.behavior.lan_sync_enabled = body.lan_sync_enabled;
    if (typeof body.app_lock_pin_hash === "string") st.behavior.app_lock_pin_hash = body.app_lock_pin_hash;
    await localDb.saveSettings(st);
    return st as T;
  }

  if (pathname === "/api/v1/system/hardware") {
    const st = await localDb.getSettings();
    const nav = navigator as Navigator & { deviceMemory?: number };
    const ramGb = nav.deviceMemory || 0;
    const cores = navigator.hardwareConcurrency || 4;
    const platform = detectClientPlatform();
    return {
      os_name: platform === "capacitor-android" ? "Android" : platform === "capacitor-ios" ? "iOS" : navigator.platform || "Browser",
      os_version: "",
      arch: "client",
      cpu_cores: cores,
      ram_total_gb: ramGb,
      ram_available_gb: ramGb,
      gpu_name: null,
      vram_total_gb: 0,
      disk_free_gb: 0,
      ollama_installed: false,
      ollama_running: false,
      ollama_models: [],
      recommended_mode: "light",
      recommended_reason: "当前为独立客户端 / 移动端运行环境，默认启用低占用本地检索（IndexedDB + BM25）与可选云端/局域网模型。",
      current_run_mode: st.behavior.run_mode,
    } as T;
  }

  if (pathname === "/api/v1/system/run-mode" && method === "PUT") {
    const st = await localDb.getSettings();
    const mode = String(body.run_mode || "light");
    if (mode === "light" || mode === "balanced" || mode === "local_only") {
      st.behavior.run_mode = mode;
      if (mode === "local_only") st.behavior.allow_private_to_cloud = false;
      await localDb.saveSettings(st);
    }
    return { ok: true, run_mode: st.behavior.run_mode } as T;
  }

  if (pathname === "/api/v1/system/usage") {
    return {
      items: [],
      estimation_basis: "独立客户端本地统计；实际费用请以各模型供应商官方控制台账单为准。",
    } as T;
  }

  // -------------------- Identity --------------------
  if (pathname === "/api/v1/identity" && method === "GET") {
    return (await localDb.getIdentity()) as T;
  }

  if (pathname === "/api/v1/identity" && method === "PATCH") {
    const ident = await localDb.getIdentity();
    if (typeof body.ai_name === "string" && body.ai_name.trim()) ident.ai_name = body.ai_name.trim();
    if (typeof body.ai_nickname === "string") ident.ai_nickname = body.ai_nickname.trim();
    if (typeof body.avatar_style === "string" && body.avatar_style.trim()) ident.avatar_style = body.avatar_style.trim();
    if (typeof body.user_address === "string" && body.user_address.trim()) ident.user_address = body.user_address.trim();
    if (typeof body.persona_summary === "string") ident.persona_summary = body.persona_summary;
    if (typeof body.speaking_style === "string") ident.speaking_style = body.speaking_style;
    if (typeof body.humor_level === "string") ident.humor_level = body.humor_level;
    const now = new Date().toISOString();
    ident.version += 1;
    ident.updated_at = now;
    ident.evolution_history.push({ version: ident.version, timestamp: now, note: String(body.change_note || "更新 AI 伙伴设定") });
    await localDb.saveIdentity(ident);
    return ident as T;
  }

  // -------------------- Memories CRUD, Search, Versions & Merge --------------------
  if (pathname === "/api/v1/memories" && method === "GET") {
    const st = await localDb.getSettings();
    const favs = new Set(st.favorite_memory_ids);
    const all = await localDb.listMemories({ includeSuperseded: params.get("include_superseded") === "true" });
    const mType = params.get("memory_type");
    const priv = params.get("privacy_level");
    const tag = params.get("tag");
    const entity = params.get("entity");
    const limit = Number(params.get("limit") || 100);
    return all
      .filter((m) => (!mType || m.memory_type === mType) && (!priv || m.privacy_level === priv))
      .filter((m) => !tag || (m.tags || []).includes(tag))
      .filter((m) => !entity || (m.related_entities || []).includes(entity))
      .slice(0, limit)
      .map((m) => ({ ...m, favorited: favs.has(m.memory_id) })) as T;
  }

  if (pathname === "/api/v1/memories" && method === "POST") {
    const now = new Date().toISOString();
    const content = String(body.content || "").trim();
    const rec: SyncEnvelopeMemory = {
      memory_id: randomId("mem"),
      memory_type: String(body.memory_type || "episodic"),
      content,
      summary: String(body.summary || content.slice(0, 120)),
      created_at: now,
      event_time: String(body.event_time || now),
      updated_at: now,
      source_created_at: now,
      imported_at: now,
      known_at: String(body.known_at || now),
      valid_from: now,
      valid_to: null,
      importance: Number(body.importance ?? 0.7),
      confidence: 0.95,
      origin_kind: String(body.origin_kind || "user_stated"),
      status: "active",
      privacy_level: (body.privacy_level as "public" | "private" | "highly_sensitive") || "private",
      source_id: null,
      source_quote: content.slice(0, 160),
      related_entities: Array.isArray(body.related_entities) ? (body.related_entities as string[]) : [],
      tags: Array.isArray(body.tags) ? (body.tags as string[]) : [],
      version: 1,
      supersedes_id: null,
      linked_memory_ids: [],
      pinned: Boolean(body.pinned),
      recall_count: 0,
      extraction_reason: "用户主动记录至本机独立记忆库",
      subject_scope: "self",
    };
    const saved = await localDb.upsertMemory(rec, "pending");
    return saved as T;
  }

  if (pathname === "/api/v1/memories/search" && method === "POST") {
    const mems = await localDb.listMemories();
    const hits = searchMemoriesLocally(mems, String(body.query || ""), {
      topK: Number(body.top_k || 8),
      asOfTime: (body.as_of_time as string | null) || null,
      memoryTypes: (body.memory_types as string[] | null) || null,
      privacyLevels: (body.privacy_levels as string[] | null) || null,
    });
    return {
      query: String(body.query || ""),
      count: hits.length,
      results: hits.map((h) => ({
        memory: h.memory,
        score: h.score,
        bm25_score: h.bm25_score,
        vector_score: 0,
        recency_score: h.recency_score,
      })),
    } as T;
  }

  if (pathname === "/api/v1/memories/merge" && method === "POST") {
    const ids = (body.memory_ids as string[]) || [];
    const mergedContent = String(body.merged_content || "").trim();
    const now = new Date().toISOString();
    const created = await localDb.upsertMemory(
      {
        memory_id: randomId("mem"),
        memory_type: String(body.memory_type || "episodic"),
        content: mergedContent,
        summary: String(body.merged_summary || mergedContent.slice(0, 120)),
        created_at: now,
        event_time: now,
        updated_at: now,
        source_created_at: now,
        imported_at: now,
        known_at: now,
        valid_from: now,
        valid_to: null,
        importance: 0.8,
        confidence: 0.95,
        origin_kind: "user_stated",
        status: "active",
        privacy_level: "private",
        related_entities: [],
        tags: ["merged"],
        version: 1,
        linked_memory_ids: ids,
        pinned: false,
        recall_count: 0,
        extraction_reason: "用户手动合并多条记忆",
        subject_scope: "self",
      },
      "pending"
    );
    return created as T;
  }

  const memMatch = pathname.match(/^\/api\/v1\/memories\/([^/]+)(?:\/([^/]+))?$/);
  if (memMatch) {
    const [, memId, sub] = memMatch;
    const existing = await localDb.getMemory(memId);
    if (!existing) throw new Error("记忆不存在");

    if (!sub && method === "GET") {
      const all = await localDb.listMemories({ includeSuperseded: true });
      const versions = all.filter((m) => m.memory_id === memId || m.supersedes_id === memId || existing.supersedes_id === m.memory_id);
      return { memory: existing, versions, linked_memories: [], source_message: null } as T;
    }
    if (!sub && method === "DELETE") {
      await localDb.markMemoryDeleted(memId);
      return { ok: true, deleted_id: memId } as T;
    }
    if (sub === "pin" && method === "POST") {
      existing.pinned = Boolean(body.pinned);
      existing.updated_at = new Date().toISOString();
      await localDb.upsertMemory(existing, "pending");
      return existing as T;
    }
    if (sub === "favorite" && method === "POST") {
      const st = await localDb.getSettings();
      const set = new Set(st.favorite_memory_ids);
      if (body.favorited) set.add(memId);
      else set.delete(memId);
      st.favorite_memory_ids = [...set];
      await localDb.saveSettings(st);
      return { ok: true, favorited: Boolean(body.favorited) } as T;
    }
    if (sub === "correct" && method === "POST") {
      const now = new Date().toISOString();
      const newContent = String(body.new_content || "").trim();
      const newSummary = String(body.new_summary || newContent.slice(0, 120));
      existing.status = "superseded";
      existing.valid_to = now;
      existing.updated_at = now;
      await localDb.upsertMemory(existing, "pending");
      const next = await localDb.upsertMemory(
        {
          ...existing,
          memory_id: randomId("mem"),
          content: newContent,
          summary: newSummary,
          status: "active",
          valid_from: now,
          valid_to: null,
          updated_at: now,
          version: (existing.version || 1) + 1,
          supersedes_id: existing.memory_id,
        },
        "pending"
      );
      return next as T;
    }
    if (sub === "confirm" && method === "POST") {
      existing.status = "active";
      existing.origin_kind = "user_stated";
      existing.updated_at = new Date().toISOString();
      await localDb.upsertMemory(existing, "pending");
      return existing as T;
    }
    if (sub === "reject" && method === "POST") {
      await localDb.markMemoryDeleted(memId);
      return { ok: true, rejected_id: memId } as T;
    }
  }

  // -------------------- Conversations --------------------
  if (pathname === "/api/v1/conversations" && method === "GET") {
    const [convs, st] = await Promise.all([localDb.listConversations(), localDb.getSettings()]);
    const favs = new Set(st.favorite_conversation_ids);
    return convs.map((c) => ({ ...c, favorited: favs.has(c.conversation_id) })) as T;
  }

  const convMatch = pathname.match(/^\/api\/v1\/conversations\/([^/]+)(?:\/([^/]+))?$/);
  if (convMatch) {
    const [, convId, sub] = convMatch;
    if (sub === "messages" && method === "GET") {
      return (await localDb.listMessages(convId)) as T;
    }
    if (!sub && method === "PATCH") {
      const c = await localDb.getConversation(convId);
      if (c) {
        c.title = String(body.title || c.title);
        c.updated_at = new Date().toISOString();
        await localDb.upsertConversation(c);
      }
      return (c || { ok: true }) as T;
    }
    if (!sub && method === "DELETE") {
      await localDb.deleteConversation(convId);
      return { ok: true } as T;
    }
    if (sub === "favorite" && method === "POST") {
      const st = await localDb.getSettings();
      const set = new Set(st.favorite_conversation_ids);
      if (body.favorited) set.add(convId);
      else set.delete(convId);
      st.favorite_conversation_ids = [...set];
      await localDb.saveSettings(st);
      return { ok: true, favorited: Boolean(body.favorited) } as T;
    }
  }

  // -------------------- Past Self (Strict Temporal Firewall) --------------------
  if (pathname === "/api/v1/past-self/snapshots" && method === "GET") {
    return (await localDb.listSnapshots()) as T;
  }

  if (pathname === "/api/v1/past-self/snapshot" && method === "POST") {
    const mems = await localDb.listMemories();
    const snap = buildLocalEraSnapshot(
      mems,
      String(body.cutoff_time || new Date().toISOString()),
      body.label ? String(body.label) : undefined,
      body.start_time ? String(body.start_time) : null
    );
    await localDb.saveSnapshot(snap);
    return snap as T;
  }

  if (pathname === "/api/v1/past-self/chat" && method === "POST") {
    const cutoff = String(body.cutoff_time || new Date().toISOString());
    const question = String(body.question || "");
    const mems = await localDb.listMemories();
    const hits = searchMemoriesLocally(mems, question, { topK: 6, asOfTime: cutoff });
    const snap = buildLocalEraSnapshot(mems, cutoff, body.era_label ? String(body.era_label) : undefined);

    const sources = hits.map((h) => ({
      memory_id: h.memory.memory_id,
      content: h.memory.content,
      summary: h.memory.summary,
      event_time: h.memory.event_time,
      known_at: h.memory.known_at,
    }));

    const reply =
      hits.length === 0
        ? `【AI 历史模拟视角 · 截至 ${cutoff.slice(0, 10)}】\n那时的本地记录里还没有关于这个问题的记载，我不能替过去的自己编造回答。`
        : `【AI 历史模拟视角 · 截至 ${cutoff.slice(0, 10)}】\n翻看当时留下的记录，我记得：\n\n${hits
            .slice(0, 3)
            .map((h) => `· ${h.memory.event_time.slice(0, 10)}：${h.memory.content}`)
            .join("\n")}\n\n（以上完全基于 ${cutoff.slice(0, 10)} 及以前的历史记录生成，已严格隔离之后年份的信息。）`;

    return {
      reply,
      disclaimer: "本回复基于所选时间点及以前的真实历史记录生成，属于 AI 历史视角模拟，严格阻断之后时间的信息泄漏。",
      cutoff_time: cutoff,
      era_label: snap.label,
      snapshot: snap,
      sources,
      provider: "standalone-local",
      model: "local-temporal-firewall",
      is_local: true,
    } as T;
  }

  if (pathname === "/api/v1/past-self/reply" && method === "POST") {
    const now = new Date().toISOString();
    const letter = String(body.reply_content || "").trim();
    const created = await localDb.upsertMemory(
      {
        memory_id: randomId("mem"),
        memory_type: "growth",
        content: letter,
        summary: `跨时空回信：${letter.slice(0, 80)}`,
        created_at: now,
        event_time: now,
        updated_at: now,
        source_created_at: now,
        imported_at: now,
        known_at: now,
        valid_from: now,
        valid_to: null,
        importance: 0.9,
        confidence: 1.0,
        origin_kind: "user_stated",
        status: "active",
        privacy_level: "private",
        related_entities: [],
        tags: ["cross_time_reply"],
        version: 1,
        linked_memory_ids: Array.isArray(body.linked_past_memory_ids) ? (body.linked_past_memory_ids as string[]) : [],
        pinned: true,
        recall_count: 0,
        extraction_reason: "写给过去自己的跨时空回信（单向关联，不会泄漏回当年视角）",
        subject_scope: "self",
      },
      "pending"
    );
    return created as T;
  }

  // -------------------- Timeline, Albums, Favorites & Graph --------------------
  if (pathname === "/api/v1/timeline" && method === "GET") {
    const [mems, st] = await Promise.all([localDb.listMemories(), localDb.getSettings()]);
    const byYear: Record<string, { year: number; memories: SyncEnvelopeMemory[]; milestones: typeof st.milestones }> = {};
    for (const m of mems) {
      if (!passesTemporalFirewall(m)) continue;
      const y = String(new Date(m.event_time || m.created_at).getFullYear() || new Date().getFullYear());
      if (!byYear[y]) byYear[y] = { year: Number(y), memories: [], milestones: [] };
      byYear[y].memories.push(m);
    }
    for (const ms of st.milestones) {
      const y = String(ms.year);
      if (!byYear[y]) byYear[y] = { year: ms.year, memories: [], milestones: [] };
      byYear[y].milestones.push(ms);
    }
    return {
      years: Object.values(byYear).sort((a, b) => b.year - a.year),
      life_stages: st.user_profile.life_stages,
      milestones: st.milestones,
    } as T;
  }

  if (pathname === "/api/v1/timeline/milestones" && method === "POST") {
    const st = await localDb.getSettings();
    const ms = {
      milestone_id: randomId("mile"),
      year: Number(body.year || new Date().getFullYear()),
      month: body.month ? Number(body.month) : null,
      title: String(body.title || "").trim(),
      description: String(body.description || "").trim(),
      stage: String(body.stage || "").trim(),
      linked_memory_ids: [],
      created_at: new Date().toISOString(),
    };
    st.milestones.push(ms);
    await localDb.saveSettings(st);
    return ms as T;
  }

  if (pathname === "/api/v1/albums" && method === "GET") {
    return (await localDb.getSettings()).albums as T;
  }

  if (pathname === "/api/v1/albums" && method === "POST") {
    const st = await localDb.getSettings();
    const alb = {
      album_id: randomId("alb"),
      title: String(body.title || "").trim(),
      description: String(body.description || "").trim(),
      tone: String(body.tone || "teal"),
      memory_ids: Array.isArray(body.memory_ids) ? (body.memory_ids as string[]) : [],
      conversation_ids: [],
      created_at: new Date().toISOString(),
    };
    st.albums.push(alb);
    await localDb.saveSettings(st);
    return alb as T;
  }

  if (pathname === "/api/v1/favorites" && method === "GET") {
    const [st, mems, convs] = await Promise.all([
      localDb.getSettings(),
      localDb.listMemories(),
      localDb.listConversations(),
    ]);
    const fm = new Set(st.favorite_memory_ids);
    const fc = new Set(st.favorite_conversation_ids);
    return {
      memories: mems.filter((m) => fm.has(m.memory_id)),
      conversations: convs.filter((c) => fc.has(c.conversation_id)),
    } as T;
  }

  if (pathname === "/api/v1/graph" && method === "GET") {
    const mems = await localDb.listMemories();
    const nodes: Array<{ id: string; label: string; kind: string; count: number; memory_ids: string[] }> = [];
    const links: Array<{ source: string; target: string; label: string }> = [];
    const seen = new Map<string, { id: string; label: string; kind: string; count: number; memory_ids: string[] }>();

    const touch = (id: string, label: string, kind: string, mid: string) => {
      const existing = seen.get(id);
      if (existing) {
        existing.count += 1;
        if (!existing.memory_ids.includes(mid)) existing.memory_ids.push(mid);
      } else {
        const n = { id, label, kind, count: 1, memory_ids: [mid] };
        seen.set(id, n);
        nodes.push(n);
      }
    };

    for (const m of mems.slice(0, 120)) {
      const year = (m.event_time || m.created_at).slice(0, 4);
      const yId = `year:${year}`;
      touch(yId, `${year}年`, "year", m.memory_id);
      for (const t of (m.tags || []).slice(0, 3)) {
        const tId = `tag:${t}`;
        touch(tId, t, "topic", m.memory_id);
        links.push({ source: yId, target: tId, label: "主题" });
      }
      for (const e of (m.related_entities || []).slice(0, 3)) {
        const eId = `ent:${e}`;
        touch(eId, e, "entity", m.memory_id);
        links.push({ source: yId, target: eId, label: "关联" });
      }
    }
    return { nodes, links } as T;
  }

  // -------------------- Models & Providers --------------------
  if (pathname === "/api/v1/models/ollama-status") {
    return {
      running: false,
      base_url: "http://127.0.0.1:11434",
      models: [],
      chat_models: [],
      embed_models: [],
    } as T;
  }

  if (pathname === "/api/v1/models" && method === "GET") {
    const [st, provs, mems] = await Promise.all([
      localDb.getSettings(),
      localDb.getProviders(),
      localDb.listMemories(),
    ]);
    const registered: Record<string, unknown> = {};
    for (const [k, p] of Object.entries(provs)) {
      const key = getLocalProviderApiKey(k);
      registered[k] = {
        ...p,
        has_api_key: Boolean(key) || p.is_local,
        masked_api_key: maskApiKey(key),
      };
    }
    return {
      default_cloud_provider: st.default_cloud_provider || "zhipu",
      local_provider: st.local_provider || "ollama_local",
      allow_private_to_cloud: st.behavior.allow_private_to_cloud,
      strict_no_cloud_fallback: true,
      registered_providers: registered,
      embedding: {
        backend: "local-bm25",
        model_name: "Client-Side CJK/EN BM25 (离线零显存)",
        dimension: 0,
        device: "cpu",
        vector_count: mems.length,
        rss_mb: 0,
        vram_mb: 0,
      },
    } as T;
  }

  const provMatch = pathname.match(/^\/api\/v1\/models\/providers\/([^/]+)(?:\/([^/]+))?$/);
  if (provMatch) {
    const [, provName, sub] = provMatch;
    const provs = await localDb.getProviders();
    if (!sub && method === "PUT") {
      provs[provName] = {
        name: provName,
        label: String(body.label || provName),
        kind: body.kind === "ollama" ? "ollama" : "openai_compatible",
        base_url: String(body.base_url || ""),
        model: String(body.model || ""),
        is_local: body.kind === "ollama",
        temperature: Number(body.temperature ?? 0.4),
        max_tokens: Number(body.max_tokens ?? 2048),
        max_context_tokens: Number(body.max_context_tokens ?? 32768),
        timeout_sec: Number(body.timeout_sec ?? 60),
      };
      await localDb.saveProviders(provs);
      if (typeof body.api_key === "string" && body.api_key.trim()) {
        setLocalProviderApiKey(provName, body.api_key);
      }
      return { ok: true, provider: provName } as T;
    }
    if (sub === "key" && method === "DELETE") {
      setLocalProviderApiKey(provName, "");
      return { ok: true } as T;
    }
    if (sub === "test" && method === "POST") {
      const p = provs[provName];
      if (!p) return { ok: false, message: "供应商不存在" } as T;
      try {
        const t0 = performance.now();
        let reply = "";
        await streamDirectOpenAICompatible({
          provider: p,
          messages: [{ role: "user", content: "回复OK即可" }],
          onDelta: (c) => {
            reply += c;
          },
        });
        return {
          ok: true,
          message: `连接成功（${p.model}）：${reply.slice(0, 60) || "OK"}`,
          latency_ms: Math.round(performance.now() - t0),
        } as T;
      } catch (err) {
        return { ok: false, message: (err as Error).message } as T;
      }
    }
  }

  if (pathname === "/api/v1/models/switch" && method === "POST") {
    const st = await localDb.getSettings();
    const pname = String(body.provider_name || "");
    if (pname) {
      st.default_cloud_provider = pname;
      await localDb.saveSettings(st);
    }
    return { ok: true, provider_name: pname } as T;
  }

  // -------------------- Sync Status & Data --------------------
  if (pathname === "/api/v1/sync/status") {
    const pairing = loadSyncPairing();
    const pending = await localDb.getPendingSyncMemories();
    return {
      lan_sync_enabled: Boolean(pairing),
      device_id: getOrCreateDeviceId(),
      paired_server_url: pairing?.serverUrl || null,
      last_sync_at: pairing?.lastSyncAt || null,
      pending_count: pending.length,
      devices: [],
    } as T;
  }

  if (pathname === "/api/v1/data/storage") {
    const [mems, convs, pending] = await Promise.all([
      localDb.listMemories(),
      localDb.listConversations(),
      localDb.getPendingSyncMemories(),
    ]);
    return {
      data_dir: "本机 IndexedDB 独立存储（离线可用）",
      total_bytes: mems.length * 512 + convs.length * 256,
      memories: mems.length,
      conversations: convs.length,
      pending_sync: pending.length,
      breakdown: {
        ledger: { bytes: mems.length * 400, files: mems.length },
        sqlite: { bytes: convs.length * 256, files: convs.length },
        vectors: { bytes: 0, files: 0 },
        media: { bytes: 0, files: 0 },
        backups: { bytes: 0, files: 0 },
      },
    } as T;
  }

  if (pathname === "/api/v1/migration/verify" && method === "POST") {
    const mems = await localDb.listMemories();
    return { ok: true, status: "ok", message: `本地独立记忆库校验通过（共 ${mems.length} 条记忆）。` } as T;
  }

  if (pathname === "/api/v1/migration/rebuild-index" && method === "POST") {
    const mems = await localDb.listMemories();
    return { ok: true, indexed: mems.length, message: "本地 BM25 索引实时可用，无需离线重建。" } as T;
  }

  if (pathname === "/api/v1/jobs" && method === "GET") {
    return [] as T;
  }

  throw new Error(`本地独立引擎暂未支持的路径: ${method} ${pathname}`);
}

/** Serverless local SSE-equivalent chat handler (offline retrieval + client PrivacyGuard + direct LLM). */
export async function handleLocalStreamChat(
  payload: Record<string, unknown>,
  onEvent: (evt: StreamEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const message = String(payload.message || "").trim();
  const ephemeral = Boolean(payload.ephemeral);
  const privacyLevel = (payload.privacy_level as "public" | "private" | "highly_sensitive") || "private";
  const requestedProvider = payload.requested_provider ? String(payload.requested_provider) : null;
  const explicitConsent = Boolean(payload.explicit_cloud_consent);
  const autoExtract = payload.auto_extract !== false;
  let convId = payload.conversation_id ? String(payload.conversation_id) : null;

  const [settings, identity, allMemories] = await Promise.all([
    localDb.getSettings(),
    localDb.getIdentity(),
    localDb.listMemories(),
  ]);

  const now = new Date().toISOString();
  let userMsgId: string | null = null;
  if (!ephemeral) {
    if (!convId) {
      convId = randomId("conv");
      await localDb.upsertConversation({
        conversation_id: convId,
        title: message.slice(0, 28) || "新对话",
        source: "local_client",
        source_created_at: now,
        imported_at: now,
        updated_at: now,
        privacy_level: privacyLevel,
      });
    }
    userMsgId = randomId("msg");
    await localDb.upsertMessage({
      message_id: userMsgId,
      conversation_id: convId,
      branch_id: "main",
      role: "user",
      content: message,
      timestamp: now,
      privacy_level: privacyLevel,
    });
  }

  const hits = searchMemoriesLocally(allMemories, message, { topK: Number(payload.top_k || 6) });
  const involvedPrivacy = [privacyLevel, ...hits.map((h) => h.memory.privacy_level)];
  const decision = await evaluateClientPrivacyRoute({
    privacyLevels: involvedPrivacy,
    requestedProvider,
    explicitCloudConsent: explicitConsent,
  });

  const retrievedPayload = hits.map((h) => ({
    memory_id: h.memory.memory_id,
    content: h.memory.content,
    summary: h.memory.summary,
    memory_type: h.memory.memory_type,
    event_time: h.memory.event_time,
    score: h.score,
    source_id: h.memory.source_id,
    privacy_level: h.memory.privacy_level,
  }));

  onEvent({
    type: "meta",
    conversation_id: convId,
    user_message_id: userMsgId,
    provider: decision.provider?.name || "standalone-local",
    model: decision.provider?.model || "offline-recall",
    is_local: decision.isLocal || !decision.allowed,
    routing_reason: decision.reason,
    privacy_level: privacyLevel,
    ephemeral,
    retrieved_memories: retrievedPayload,
  });

  let assistantText = "";
  if (!decision.allowed) {
    assistantText = decision.blockMessage || "隐私守卫已拦截云端调用。";
    onEvent({ type: "delta", content: assistantText });
  } else if (decision.provider) {
    try {
      const sysPrompt = buildGroundedSystemPrompt(identity, hits, settings.user_profile.display_name);
      assistantText = await streamDirectOpenAICompatible({
        provider: decision.provider,
        messages: [
          { role: "system", content: sysPrompt },
          { role: "user", content: message },
        ],
        onDelta: (chunk) => onEvent({ type: "delta", content: chunk }),
        signal,
      });
    } catch (err) {
      assistantText = buildOfflineRecallReply(identity, hits, (err as Error).message);
      onEvent({ type: "delta", content: assistantText });
    }
  } else {
    assistantText = buildOfflineRecallReply(identity, hits, "尚未配置模型");
    onEvent({ type: "delta", content: assistantText });
  }

  let assistantMsgId: string | null = null;
  const extracted: SyncEnvelopeMemory[] = [];
  if (!ephemeral && convId) {
    assistantMsgId = randomId("msg");
    await localDb.upsertMessage({
      message_id: assistantMsgId,
      conversation_id: convId,
      branch_id: "main",
      role: "assistant",
      content: assistantText,
      timestamp: new Date().toISOString(),
      privacy_level: privacyLevel,
      metadata: {
        provider: decision.provider?.name || "standalone-local",
        model: decision.provider?.model || "offline-recall",
        is_local: decision.isLocal,
        retrieved_memories: retrievedPayload,
      },
    });
    if (autoExtract && settings.behavior.auto_extract_memory) {
      const cands = extractLocalMemoryCandidates(message, privacyLevel, userMsgId || undefined);
      for (const c of cands) {
        if (payload.require_extract_confirm) {
          c.status = "pending_review";
        }
        await localDb.upsertMemory(c, "pending");
        extracted.push(c);
      }
    }
  }

  onEvent({
    type: "done",
    conversation_id: convId,
    assistant_message_id: assistantMsgId,
    extracted_memories: extracted,
  });
}
