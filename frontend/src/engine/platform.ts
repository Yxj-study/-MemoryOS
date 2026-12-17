/**
 * Runtime platform detector, device identity, and SHA-256 helper for
 * Desktop WebView2, PWA, Mobile Browser, and Capacitor (Android/iOS).
 */

export type ClientPlatform = "capacitor-android" | "capacitor-ios" | "pwa" | "web";
export type EngineBackendMode = "desktop-http" | "standalone-local";

export interface SyncPairingConfig {
  serverUrl: string;
  deviceToken: string;
  deviceName: string;
  pairedAt: string;
  lastSyncAt: string | null;
}

const DEVICE_ID_KEY = "memoryos_device_id_v1";
const USER_ID_KEY = "memoryos_local_user_id_v1";
const PAIRING_KEY = "memoryos_lan_pairing_v1";
const ENGINE_PREF_KEY = "memoryos_engine_pref_v1";

export function detectClientPlatform(): ClientPlatform {
  const cap = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean; getPlatform?: () => string } })
    .Capacitor;
  if (cap?.isNativePlatform?.()) {
    const p = cap.getPlatform?.() || "android";
    return p === "ios" ? "capacitor-ios" : "capacitor-android";
  }
  const isStandalonePwa =
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (window.navigator as unknown as { standalone?: boolean }).standalone === true;
  if (isStandalonePwa) return "pwa";
  return "web";
}

export function isNativeCapacitor(): boolean {
  const p = detectClientPlatform();
  return p === "capacitor-android" || p === "capacitor-ios";
}

export function randomId(prefix: string): string {
  const bytes = new Uint8Array(6);
  if (typeof crypto !== "undefined" && crypto.getRandomValues) {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${prefix}_${hex}`;
}

export function getOrCreateDeviceId(): string {
  try {
    const existing = localStorage.getItem(DEVICE_ID_KEY);
    if (existing) return existing;
    const id = randomId("dev");
    localStorage.setItem(DEVICE_ID_KEY, id);
    return id;
  } catch {
    return randomId("dev");
  }
}

export function getOrCreateLocalUserId(): string {
  try {
    const existing = localStorage.getItem(USER_ID_KEY);
    if (existing) return existing;
    const id = randomId("usr");
    localStorage.setItem(USER_ID_KEY, id);
    return id;
  } catch {
    return randomId("usr");
  }
}

export function loadSyncPairing(): SyncPairingConfig | null {
  try {
    const raw = localStorage.getItem(PAIRING_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as SyncPairingConfig;
  } catch {
    return null;
  }
}

export function saveSyncPairing(cfg: SyncPairingConfig | null): void {
  try {
    if (!cfg) {
      localStorage.removeItem(PAIRING_KEY);
    } else {
      localStorage.setItem(PAIRING_KEY, JSON.stringify(cfg));
    }
  } catch {
    // ignore storage quota errors
  }
}

export function getEnginePreference(): "auto" | EngineBackendMode {
  try {
    const v = localStorage.getItem(ENGINE_PREF_KEY);
    if (v === "desktop-http" || v === "standalone-local") return v;
  } catch {
    // ignore
  }
  return "auto";
}

export function setEnginePreference(pref: "auto" | EngineBackendMode): void {
  try {
    localStorage.setItem(ENGINE_PREF_KEY, pref);
  } catch {
    // ignore
  }
}

/** Deterministic content hash (works on both HTTPS/localhost and plain HTTP LAN). */
export async function sha256Hex(text: string): Promise<string> {
  if (typeof crypto !== "undefined" && crypto.subtle) {
    try {
      const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
      return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
    } catch {
      // fall through to deterministic FNV-1a 64-bit fallback on non-secure HTTP context
    }
  }
  let h1 = 0xdeadbeef ^ text.length;
  let h2 = 0x41c6ce57 ^ text.length;
  for (let i = 0; i < text.length; i++) {
    const ch = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (h2 >>> 0).toString(16).padStart(8, "0") + (h1 >>> 0).toString(16).padStart(8, "0");
}

export async function computeMemoryContentHash(
  content: string,
  summary = "",
  tags: string[] = []
): Promise<string> {
  const canonical = JSON.stringify({
    content: content.trim(),
    summary: summary.trim(),
    tags: [...tags].sort(),
  });
  return sha256Hex(canonical);
}
