/**
 * Serverless Local-First Persistent Store (IndexedDB) for PWA, Mobile Browser & Capacitor.
 *
 * Every memory record carries the full Local-First Sync Envelope:
 *   memory_id (global UUID), user_id, device_id, created_at, updated_at,
 *   version, sync_status ("pending" | "synced" | "conflict"), deleted, content_hash.
 *
 * Zero personal developer data is preloaded — every new install starts 100% clean.
 */

import type { AppSettings, ConversationItem, EraSnapshot, MemoryItem, MessageItem } from "@/lib/api";
import { computeMemoryContentHash, getOrCreateDeviceId, getOrCreateLocalUserId } from "@/engine/platform";

export interface SyncEnvelopeMemory extends MemoryItem {
  user_id?: string;
  device_id?: string;
  sync_status?: "pending" | "synced" | "conflict";
  deleted?: boolean;
  content_hash?: string;
}

export interface LocalIdentityState {
  ai_name: string;
  ai_nickname: string;
  avatar_style: string;
  user_address: string;
  persona_summary: string;
  speaking_style: string;
  humor_level: string;
  reply_preferences: string[];
  shared_milestones: string[];
  version: number;
  created_at: string;
  updated_at: string;
  evolution_history: Array<{ version: number; timestamp: string; note: string }>;
}

export interface LocalProviderConfig {
  name: string;
  label: string;
  kind: "openai_compatible" | "ollama";
  base_url: string;
  model: string;
  is_local: boolean;
  temperature: number;
  max_tokens: number;
  max_context_tokens: number;
  timeout_sec: number;
}

const DB_NAME = "MemoryOS_LocalFirst_v1";
const DB_VERSION = 1;
const STORES = ["memories", "conversations", "messages", "snapshots", "meta"] as const;
type StoreName = (typeof STORES)[number];

// Runtime session key cache (never persisted into open exports or logs)
const SESSION_API_KEYS = new Map<string, string>();
const KEY_STORAGE_PREFIX = "memoryos_local_key_enc_v1_";

export function setLocalProviderApiKey(providerName: string, apiKey: string, persistOnDevice = true): void {
  const clean = apiKey.trim();
  if (!clean) {
    SESSION_API_KEYS.delete(providerName);
    try {
      localStorage.removeItem(KEY_STORAGE_PREFIX + providerName);
    } catch {
      // ignore
    }
    return;
  }
  SESSION_API_KEYS.set(providerName, clean);
  if (persistOnDevice) {
    try {
      // Lightweight device-local obfuscation for browser/WebView; native Capacitor uses Keystore/Keychain bridge
      localStorage.setItem(KEY_STORAGE_PREFIX + providerName, btoa(unescape(encodeURIComponent(clean))));
    } catch {
      // ignore
    }
  }
}

export function getLocalProviderApiKey(providerName: string): string {
  const inMem = SESSION_API_KEYS.get(providerName);
  if (inMem) return inMem;
  try {
    const raw = localStorage.getItem(KEY_STORAGE_PREFIX + providerName);
    if (!raw) return "";
    const decoded = decodeURIComponent(escape(atob(raw)));
    SESSION_API_KEYS.set(providerName, decoded);
    return decoded;
  } catch {
    return "";
  }
}

export function maskApiKey(key: string): string {
  if (!key) return "";
  if (key.length <= 8) return "****";
  return `${key.slice(0, 4)}...${key.slice(-4)}`;
}

export function defaultSettings(): AppSettings & {
  behavior: AppSettings["behavior"] & {
    run_mode: "light" | "balanced" | "local_only";
    lan_sync_enabled: boolean;
    app_lock_pin_hash: string;
  };
  default_cloud_provider?: string | null;
  local_provider?: string | null;
} {
  return {
    onboarding_completed: false,
    user_profile: {
      display_name: "",
      bio: "",
      avatar_text: "拾",
      life_stages: [],
    },
    appearance: {
      theme: "light",
      font_size: "md",
    },
    behavior: {
      auto_extract_memory: true,
      allow_private_to_cloud: false,
      auto_backup_enabled: false,
      auto_backup_interval_days: 7,
      run_mode: "light",
      lan_sync_enabled: false,
      app_lock_pin_hash: "",
    },
    default_cloud_provider: "zhipu",
    local_provider: "ollama_local",
    favorite_memory_ids: [],
    favorite_conversation_ids: [],
    albums: [],
    milestones: [],
    data_dir: "本机 IndexedDB 独立记忆库（离线可用）",
    version: "0.1.0-beta",
  };
}

export function defaultIdentity(): LocalIdentityState {
  const now = new Date().toISOString();
  return {
    ai_name: "拾忆",
    ai_nickname: "",
    avatar_style: "wutong-teal",
    user_address: "你",
    persona_summary: "温暖、安静、尊重边界的个人长期记忆伙伴；基于真实记录协助回忆，不虚构共同经历。",
    speaking_style: "自然克制、温暖清晰、重视事实与时间脉络",
    humor_level: "subtle",
    reply_preferences: ["回答历史事实时优先标注记录出处", "未检索到可靠记录时诚实说明不知道"],
    shared_milestones: [],
    version: 1,
    created_at: now,
    updated_at: now,
    evolution_history: [{ version: 1, timestamp: now, note: "初始化独立记忆档案" }],
  };
}

export function defaultProviders(): Record<string, LocalProviderConfig> {
  return {
    zhipu: {
      name: "zhipu",
      label: "智谱 GLM",
      kind: "openai_compatible",
      base_url: "https://open.bigmodel.cn/api/paas/v4",
      model: "glm-4-flash",
      is_local: false,
      temperature: 0.4,
      max_tokens: 2048,
      max_context_tokens: 32768,
      timeout_sec: 60,
    },
    deepseek: {
      name: "deepseek",
      label: "DeepSeek",
      kind: "openai_compatible",
      base_url: "https://api.deepseek.com/v1",
      model: "deepseek-chat",
      is_local: false,
      temperature: 0.4,
      max_tokens: 2048,
      max_context_tokens: 65536,
      timeout_sec: 60,
    },
    qwen: {
      name: "qwen",
      label: "通义千问 Qwen",
      kind: "openai_compatible",
      base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      model: "qwen-plus",
      is_local: false,
      temperature: 0.4,
      max_tokens: 2048,
      max_context_tokens: 32768,
      timeout_sec: 60,
    },
    openai_compat: {
      name: "openai_compat",
      label: "OpenAI / 兼容接口",
      kind: "openai_compatible",
      base_url: "https://api.openai.com/v1",
      model: "gpt-4o-mini",
      is_local: false,
      temperature: 0.4,
      max_tokens: 2048,
      max_context_tokens: 32768,
      timeout_sec: 60,
    },
    ollama_local: {
      name: "ollama_local",
      label: "Ollama 本地模型（可选）",
      kind: "ollama",
      base_url: "http://127.0.0.1:11434",
      model: "qwen3.5:9b",
      is_local: true,
      temperature: 0.4,
      max_tokens: 2048,
      max_context_tokens: 32768,
      timeout_sec: 120,
    },
  };
}

class LocalMemoryDatabase {
  private dbPromise: Promise<IDBDatabase> | null = null;

  private open(): Promise<IDBDatabase> {
    if (this.dbPromise) return this.dbPromise;
    this.dbPromise = new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains("memories")) {
          db.createObjectStore("memories", { keyPath: "memory_id" });
        }
        if (!db.objectStoreNames.contains("conversations")) {
          db.createObjectStore("conversations", { keyPath: "conversation_id" });
        }
        if (!db.objectStoreNames.contains("messages")) {
          const ms = db.createObjectStore("messages", { keyPath: "message_id" });
          ms.createIndex("by_conv", "conversation_id", { unique: false });
        }
        if (!db.objectStoreNames.contains("snapshots")) {
          db.createObjectStore("snapshots", { keyPath: "snapshot_id" });
        }
        if (!db.objectStoreNames.contains("meta")) {
          db.createObjectStore("meta", { keyPath: "key" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    return this.dbPromise;
  }

  private async getAll<T>(store: StoreName): Promise<T[]> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readonly");
      const req = tx.objectStore(store).getAll();
      req.onsuccess = () => resolve((req.result as T[]) || []);
      req.onerror = () => reject(req.error);
    });
  }

  private async getOne<T>(store: StoreName, key: string): Promise<T | undefined> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readonly");
      const req = tx.objectStore(store).get(key);
      req.onsuccess = () => resolve(req.result as T | undefined);
      req.onerror = () => reject(req.error);
    });
  }

  private async putOne<T>(store: StoreName, value: T): Promise<void> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readwrite");
      tx.objectStore(store).put(value);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  private async deleteOne(store: StoreName, key: string): Promise<void> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readwrite");
      tx.objectStore(store).delete(key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  // -------------------- Meta / Settings / Identity / Providers --------------------
  async getSettings(): Promise<ReturnType<typeof defaultSettings>> {
    const row = await this.getOne<{ key: string; value: ReturnType<typeof defaultSettings> }>("meta", "settings");
    if (!row) {
      const fresh = defaultSettings();
      await this.saveSettings(fresh);
      return fresh;
    }
    return {
      ...defaultSettings(),
      ...row.value,
      user_profile: { ...defaultSettings().user_profile, ...row.value.user_profile },
      appearance: { ...defaultSettings().appearance, ...row.value.appearance },
      behavior: { ...defaultSettings().behavior, ...row.value.behavior },
    };
  }

  async saveSettings(st: ReturnType<typeof defaultSettings>): Promise<ReturnType<typeof defaultSettings>> {
    await this.putOne("meta", { key: "settings", value: st });
    return st;
  }

  async getIdentity(): Promise<LocalIdentityState> {
    const row = await this.getOne<{ key: string; value: LocalIdentityState }>("meta", "identity");
    if (!row) {
      const fresh = defaultIdentity();
      await this.saveIdentity(fresh);
      return fresh;
    }
    return { ...defaultIdentity(), ...row.value };
  }

  async saveIdentity(ident: LocalIdentityState): Promise<LocalIdentityState> {
    await this.putOne("meta", { key: "identity", value: ident });
    return ident;
  }

  async getProviders(): Promise<Record<string, LocalProviderConfig>> {
    const row = await this.getOne<{ key: string; value: Record<string, LocalProviderConfig> }>("meta", "providers");
    if (!row) {
      const fresh = defaultProviders();
      await this.saveProviders(fresh);
      return fresh;
    }
    return { ...defaultProviders(), ...row.value };
  }

  async saveProviders(provs: Record<string, LocalProviderConfig>): Promise<void> {
    await this.putOne("meta", { key: "providers", value: provs });
  }

  // -------------------- Memories (with Local-First Sync Envelope) --------------------
  async listMemories(opts?: {
    includeSuperseded?: boolean;
    includeDeleted?: boolean;
    includePendingReview?: boolean;
  }): Promise<SyncEnvelopeMemory[]> {
    const all = await this.getAll<SyncEnvelopeMemory>("memories");
    return all
      .filter((m) => {
        if (!opts?.includeDeleted && (m.deleted || m.status === "deleted")) return false;
        if (!opts?.includeSuperseded && m.status === "superseded") return false;
        if (!opts?.includePendingReview && m.status === "pending_review") return false;
        return true;
      })
      .sort((a, b) => (b.event_time || b.created_at).localeCompare(a.event_time || a.created_at));
  }

  async getMemory(id: string): Promise<SyncEnvelopeMemory | undefined> {
    return this.getOne<SyncEnvelopeMemory>("memories", id);
  }

  async upsertMemory(
    mem: SyncEnvelopeMemory,
    markSyncStatus: "pending" | "synced" | "conflict" = "pending"
  ): Promise<SyncEnvelopeMemory> {
    const contentHash = await computeMemoryContentHash(mem.content, mem.summary, mem.tags || []);
    const enriched: SyncEnvelopeMemory = {
      ...mem,
      user_id: mem.user_id || getOrCreateLocalUserId(),
      device_id: mem.device_id || getOrCreateDeviceId(),
      content_hash: contentHash,
      sync_status: markSyncStatus,
    };
    await this.putOne("memories", enriched);
    return enriched;
  }

  async markMemoryDeleted(id: string): Promise<void> {
    const existing = await this.getMemory(id);
    if (!existing) return;
    await this.putOne("memories", {
      ...existing,
      status: "deleted",
      deleted: true,
      updated_at: new Date().toISOString(),
      sync_status: "pending",
    } satisfies SyncEnvelopeMemory);
  }

  async getPendingSyncMemories(): Promise<SyncEnvelopeMemory[]> {
    const all = await this.getAll<SyncEnvelopeMemory>("memories");
    return all.filter((m) => m.sync_status === "pending" || !m.sync_status);
  }

  // -------------------- Conversations & Messages --------------------
  async listConversations(): Promise<ConversationItem[]> {
    const all = await this.getAll<ConversationItem>("conversations");
    return all.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  }

  async getConversation(id: string): Promise<ConversationItem | undefined> {
    return this.getOne<ConversationItem>("conversations", id);
  }

  async upsertConversation(conv: ConversationItem): Promise<void> {
    await this.putOne("conversations", conv);
  }

  async deleteConversation(id: string): Promise<void> {
    await this.deleteOne("conversations", id);
    const msgs = await this.listMessages(id);
    for (const m of msgs) {
      await this.deleteOne("messages", m.message_id);
    }
  }

  async listMessages(conversationId: string): Promise<MessageItem[]> {
    const db = await this.open();
    const msgs: MessageItem[] = await new Promise((resolve, reject) => {
      const tx = db.transaction("messages", "readonly");
      const idx = tx.objectStore("messages").index("by_conv");
      const req = idx.getAll(conversationId);
      req.onsuccess = () => resolve((req.result as MessageItem[]) || []);
      req.onerror = () => reject(req.error);
    });
    return msgs.sort((a, b) => a.timestamp.localeCompare(b.timestamp));
  }

  async upsertMessage(msg: MessageItem): Promise<void> {
    await this.putOne("messages", msg);
  }

  // -------------------- Past Self Snapshots --------------------
  async listSnapshots(): Promise<EraSnapshot[]> {
    const all = await this.getAll<EraSnapshot>("snapshots");
    return all.sort((a, b) => b.cutoff_time.localeCompare(a.cutoff_time));
  }

  async saveSnapshot(snap: EraSnapshot): Promise<void> {
    await this.putOne("snapshots", snap);
  }

  // -------------------- Full Local JSON Export / Clear --------------------
  async exportFullOpenBundle(): Promise<Record<string, unknown>> {
    const [settings, identity, memories, conversations, snapshots] = await Promise.all([
      this.getSettings(),
      this.getIdentity(),
      this.listMemories({ includeSuperseded: true, includeDeleted: false }),
      this.listConversations(),
      this.listSnapshots(),
    ]);
    const messagesByConv: Record<string, MessageItem[]> = {};
    for (const c of conversations) {
      messagesByConv[c.conversation_id] = await this.listMessages(c.conversation_id);
    }
    return {
      format: "memoryos-open-bundle-v1",
      exported_at: new Date().toISOString(),
      device_id: getOrCreateDeviceId(),
      contains_api_keys: false,
      settings,
      identity,
      memories,
      conversations,
      messages_by_conversation: messagesByConv,
      snapshots,
    };
  }
}

export const localDb = new LocalMemoryDatabase();
