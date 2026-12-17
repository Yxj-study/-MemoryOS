/**
 * LAN QR-Code Pairing & Conflict-Preserving Bidirectional Incremental Sync Client.
 *
 * Works seamlessly between Mobile/PWA (IndexedDB) and Desktop (FastAPI + SQLite/JSONL):
 *  - When Desktop PC is ONLINE -> incremental push + pull over LAN with revocable device token.
 *  - When Desktop PC is OFFLINE / powered off -> client stays 100% functional using local IndexedDB;
 *    offline edits stay marked `sync_status: "pending"` and sync automatically on reconnect.
 *  - Concurrent edits on two devices NEVER blindly overwrite by timestamp — both versions are preserved!
 */

import { localDb, type SyncEnvelopeMemory } from "@/engine/localDb";
import {
  computeMemoryContentHash,
  detectClientPlatform,
  getOrCreateDeviceId,
  loadSyncPairing,
  randomId,
  saveSyncPairing,
  type SyncPairingConfig,
} from "@/engine/platform";

export interface SyncRunResult {
  ok: boolean;
  desktopOnline: boolean;
  pushed: number;
  pulled: number;
  conflicts: number;
  message: string;
  syncedAt?: string;
}

export async function pairWithDesktop(opts: {
  serverUrl: string;
  code: string;
  deviceName: string;
}): Promise<SyncPairingConfig> {
  const cleanUrl = opts.serverUrl.trim().replace(/\/+$/, "");
  const deviceId = getOrCreateDeviceId();
  const platform = detectClientPlatform();

  const resp = await fetch(`${cleanUrl}/api/v1/sync/pair/claim`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      code: opts.code.trim(),
      device_id: deviceId,
      device_name: opts.deviceName.trim() || "我的移动设备",
      platform,
    }),
  });

  if (!resp.ok) {
    let detail = `配对失败 (${resp.status})`;
    try {
      const err = (await resp.json()) as { detail?: string };
      if (err.detail) detail = err.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  const data = (await resp.json()) as {
    device_token: string;
    device_name: string;
    paired_at: string;
  };
  const cfg: SyncPairingConfig = {
    serverUrl: cleanUrl,
    deviceToken: data.device_token,
    deviceName: data.device_name,
    pairedAt: data.paired_at,
    lastSyncAt: null,
  };
  saveSyncPairing(cfg);
  return cfg;
}

export function unpairDesktopLocally(): void {
  saveSyncPairing(null);
}

export async function checkPairedDesktopOnline(): Promise<boolean> {
  const pairing = loadSyncPairing();
  if (!pairing) return false;
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2000);
    const resp = await fetch(`${pairing.serverUrl}/api/v1/health`, { signal: controller.signal });
    clearTimeout(timer);
    return resp.ok;
  } catch {
    return false;
  }
}

export async function syncWithPairedDesktop(): Promise<SyncRunResult> {
  const pairing = loadSyncPairing();
  if (!pairing) {
    return {
      ok: false,
      desktopOnline: false,
      pushed: 0,
      pulled: 0,
      conflicts: 0,
      message: "尚未配对电脑端，当前仅在本地独立运行。",
    };
  }

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-MemoryOS-Device-Token": pairing.deviceToken,
  };

  try {
    // 1. Push pending local edits to Desktop
    const pending = await localDb.getPendingSyncMemories();
    let pushed = 0;
    let conflicts = 0;
    if (pending.length > 0) {
      const pushResp = await fetch(`${pairing.serverUrl}/api/v1/sync/push`, {
        method: "POST",
        headers,
        body: JSON.stringify({ memories: pending }),
      });
      if (pushResp.status === 401) {
        return {
          ok: false,
          desktopOnline: true,
          pushed: 0,
          pulled: 0,
          conflicts: 0,
          message: "该设备授权已在电脑端被撤销，请重新扫码配对。",
        };
      }
      if (!pushResp.ok) {
        throw new Error(`推送失败 (${pushResp.status})`);
      }
      const pushData = (await pushResp.json()) as {
        inserted: number;
        updated: number;
        deleted: number;
        conflicts?: unknown[];
      };
      pushed = (pushData.inserted || 0) + (pushData.updated || 0) + (pushData.deleted || 0);
      conflicts += pushData.conflicts?.length || 0;
      for (const m of pending) {
        await localDb.upsertMemory(m, "synced");
      }
    }

    // 2. Pull incremental changes from Desktop since lastSyncAt
    const pullResp = await fetch(`${pairing.serverUrl}/api/v1/sync/pull`, {
      method: "POST",
      headers,
      body: JSON.stringify({ since: pairing.lastSyncAt, limit: 500 }),
    });
    if (pullResp.status === 401) {
      return {
        ok: false,
        desktopOnline: true,
        pushed,
        pulled: 0,
        conflicts,
        message: "设备授权已失效，请重新配对。",
      };
    }
    if (!pullResp.ok) {
      throw new Error(`拉取失败 (${pullResp.status})`);
    }
    const pullData = (await pullResp.json()) as {
      server_time: string;
      memories: SyncEnvelopeMemory[];
    };

    let pulled = 0;
    for (const remote of pullData.memories || []) {
      const existing = await localDb.getMemory(remote.memory_id);
      if (!existing) {
        await localDb.upsertMemory(remote, "synced");
        pulled++;
        continue;
      }
      const localHash = existing.content_hash || (await computeMemoryContentHash(existing.content, existing.summary, existing.tags || []));
      const remoteHash = remote.content_hash || (await computeMemoryContentHash(remote.content, remote.summary, remote.tags || []));
      if (localHash === remoteHash && Boolean(existing.deleted) === Boolean(remote.deleted)) {
        continue;
      }
      if (existing.sync_status === "pending") {
        // Local has unsynced conflicting edit -> preserve remote as a conflict sibling!
        const conflictCopy: SyncEnvelopeMemory = {
          ...remote,
          memory_id: randomId("mem"),
          tags: Array.from(new Set([...(remote.tags || []), "sync_conflict", `conflict_of:${existing.memory_id}`])),
          supersedes_id: existing.memory_id,
          linked_memory_ids: [existing.memory_id],
          extraction_reason: "局域网同步检测到并发编辑，已保留电脑端版本未覆盖本地记录",
        };
        await localDb.upsertMemory(conflictCopy, "conflict");
        conflicts++;
      } else {
        await localDb.upsertMemory(remote, "synced");
        pulled++;
      }
    }

    const updatedCfg: SyncPairingConfig = {
      ...pairing,
      lastSyncAt: pullData.server_time || new Date().toISOString(),
    };
    saveSyncPairing(updatedCfg);

    return {
      ok: true,
      desktopOnline: true,
      pushed,
      pulled,
      conflicts,
      syncedAt: updatedCfg.lastSyncAt || undefined,
      message: `同步完成：上传 ${pushed} 条，拉取 ${pulled} 条${conflicts ? `，保留冲突分支 ${conflicts} 条` : ""}。`,
    };
  } catch (err) {
    const msg = (err as Error).message || "";
    const looksOffline = /fetch|network|abort|failed/i.test(msg);
    return {
      ok: false,
      desktopOnline: !looksOffline,
      pushed: 0,
      pulled: 0,
      conflicts: 0,
      message: looksOffline
        ? "电脑端当前离线或不在同一局域网。你可继续在本地离线浏览与新增记忆，待连接恢复后自动增量同步。"
        : msg,
    };
  }
}
