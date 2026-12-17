import { handleLocalApiRequest, handleLocalStreamChat } from "@/engine/localRouter";
import { getEnginePreference, isNativeCapacitor, type EngineBackendMode } from "@/engine/platform";

let _resolvedMode: EngineBackendMode | null = null;
let _probePromise: Promise<EngineBackendMode> | null = null;

export function getResolvedEngineMode(): EngineBackendMode {
  return _resolvedMode || (isNativeCapacitor() ? "standalone-local" : "desktop-http");
}

export function resetEngineModeDetection(): void {
  _resolvedMode = null;
  _probePromise = null;
}

export async function resolveEngineMode(): Promise<EngineBackendMode> {
  if (_resolvedMode) return _resolvedMode;
  const pref = getEnginePreference();
  if (pref === "standalone-local" || isNativeCapacitor()) {
    _resolvedMode = "standalone-local";
    return _resolvedMode;
  }
  if (pref === "desktop-http") {
    _resolvedMode = "desktop-http";
    return _resolvedMode;
  }
  if (!_probePromise) {
    _probePromise = (async () => {
      try {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 1200);
        const resp = await fetch("/api/v1/health", { signal: controller.signal });
        clearTimeout(timer);
        if (resp.ok) {
          const ct = resp.headers.get("content-type") || "";
          if (ct.includes("application/json")) {
            _resolvedMode = "desktop-http";
            return _resolvedMode;
          }
        }
      } catch {
        // No FastAPI backend reachable -> operate 100% standalone locally
      }
      _resolvedMode = "standalone-local";
      return _resolvedMode;
    })();
  }
  return _probePromise;
}

export interface MemoryItem {
  memory_id: string;
  memory_type: string;
  content: string;
  summary: string;
  created_at: string;
  event_time: string;
  updated_at: string;
  source_created_at: string;
  imported_at: string;
  known_at: string;
  valid_from: string;
  valid_to?: string | null;
  importance: number;
  confidence: number;
  origin_kind: string;
  status: string;
  privacy_level: "public" | "private" | "highly_sensitive";
  source_id?: string | null;
  source_quote?: string | null;
  related_entities: string[];
  tags: string[];
  version: number;
  supersedes_id?: string | null;
  linked_memory_ids: string[];
  pinned: boolean;
  recall_count: number;
  favorited?: boolean;
  extraction_reason?: string;
  subject_scope?: "self" | "other" | "quoted";
}

export interface ConversationItem {
  conversation_id: string;
  title: string;
  source: string;
  external_id?: string | null;
  source_created_at: string;
  imported_at: string;
  updated_at: string;
  privacy_level: "public" | "private" | "highly_sensitive";
  favorited?: boolean;
}

export interface MessageItem {
  message_id: string;
  conversation_id: string;
  parent_message_id?: string | null;
  branch_id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  timestamp: string;
  privacy_level: string;
  metadata?: Record<string, unknown>;
}

export interface ProviderInfo {
  name: string;
  label: string;
  kind: string;
  base_url: string;
  model: string;
  is_local: boolean;
  has_api_key: boolean;
  masked_api_key: string;
  max_context_tokens: number;
  max_tokens: number;
  temperature: number;
  timeout_sec: number;
}

export interface ModelsResponse {
  default_cloud_provider: string;
  local_provider: string;
  allow_private_to_cloud: boolean;
  strict_no_cloud_fallback: boolean;
  registered_providers: Record<string, ProviderInfo>;
  embedding: {
    backend: string;
    model_name: string;
    dimension: number;
    device: string;
    vector_count: number;
    rss_mb: number;
    vram_mb: number;
  };
}

export interface EraSnapshot {
  snapshot_id: string;
  label: string;
  cutoff_time: string;
  start_time?: string | null;
  created_at: string;
  memory_count: number;
  wishes_and_goals: string[];
  worries_and_emotions: string[];
  key_topics: string[];
  key_people: string[];
  style_samples: string[];
  summary: string;
  source_memory_ids: string[];
}

export interface AppSettings {
  onboarding_completed: boolean;
  user_profile: {
    display_name: string;
    bio: string;
    avatar_text: string;
    life_stages: Array<{
      stage_id: string;
      title: string;
      start_year: number;
      end_year?: number | null;
      description: string;
    }>;
  };
  appearance: {
    theme: "light" | "dark";
    font_size: "sm" | "md" | "lg";
  };
  behavior: {
    auto_extract_memory: boolean;
    allow_private_to_cloud: boolean;
    auto_backup_enabled: boolean;
    auto_backup_interval_days: number;
    run_mode?: "light" | "balanced" | "local_only";
    lan_sync_enabled?: boolean;
    app_lock_pin_hash?: string;
  };
  favorite_memory_ids: string[];
  favorite_conversation_ids: string[];
  albums: Array<{
    album_id: string;
    title: string;
    description: string;
    tone: string;
    memory_ids: string[];
    conversation_ids: string[];
    created_at: string;
  }>;
  milestones: Array<{
    milestone_id: string;
    year: number;
    month?: number | null;
    title: string;
    description: string;
    stage: string;
    linked_memory_ids: string[];
    created_at: string;
  }>;
  data_dir?: string;
  version?: string;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const mode = await resolveEngineMode();
  if (mode === "standalone-local") {
    return handleLocalApiRequest<T>(path, init);
  }
  const isFormData = init?.body instanceof FormData;
  const headers: Record<string, string> = isFormData ? {} : { "Content-Type": "application/json" };
  const localToken = (window as unknown as { __MEMORYOS_LOCAL_TOKEN__?: string }).__MEMORYOS_LOCAL_TOKEN__;
  if (localToken) headers["X-MemoryOS-Token"] = localToken;
  let resp: Response;
  try {
    resp = await fetch(path, {
      ...init,
      headers: { ...headers, ...(init?.headers as Record<string, string> | undefined) },
    });
  } catch {
    // Graceful failover to standalone local engine when desktop server goes offline
    _resolvedMode = "standalone-local";
    return handleLocalApiRequest<T>(path, init);
  }
  if (!resp.ok) {
    let detail = `请求失败 (${resp.status})`;
    try {
      const err = await resp.json();
      detail = err.detail || JSON.stringify(err);
    } catch {
      detail = await resp.text();
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export interface StreamEvent {
  type: "meta" | "delta" | "done" | "error";
  content?: string;
  detail?: string;
  conversation_id?: string | null;
  user_message_id?: string | null;
  assistant_message_id?: string | null;
  provider?: string;
  model?: string;
  is_local?: boolean;
  routing_reason?: string;
  privacy_level?: string;
  ephemeral?: boolean;
  retrieved_memories?: Array<{
    memory_id: string;
    content: string;
    summary: string;
    memory_type: string;
    event_time: string;
    score: number;
    source_id?: string | null;
    privacy_level: string;
  }>;
  extracted_memories?: MemoryItem[];
}

export async function streamChat(
  payload: Record<string, unknown>,
  onEvent: (evt: StreamEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const mode = await resolveEngineMode();
  if (mode === "standalone-local") {
    return handleLocalStreamChat(payload, onEvent, signal);
  }
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const localToken = (window as unknown as { __MEMORYOS_LOCAL_TOKEN__?: string }).__MEMORYOS_LOCAL_TOKEN__;
  if (localToken) headers["X-MemoryOS-Token"] = localToken;
  let resp: Response;
  try {
    resp = await fetch("/api/v1/chat/stream", {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      signal,
    });
  } catch {
    _resolvedMode = "standalone-local";
    return handleLocalStreamChat(payload, onEvent, signal);
  }
  if (!resp.ok) {
    let detail = `请求失败 (${resp.status})`;
    try {
      const err = await resp.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  const reader = resp.body?.getReader();
  if (!reader) return;
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith("data:")) continue;
      const jsonStr = line.slice(5).trim();
      if (!jsonStr) continue;
      try {
        const evt = JSON.parse(jsonStr) as StreamEvent;
        onEvent(evt);
      } catch {
        // ignore partial chunk
      }
    }
  }
}
