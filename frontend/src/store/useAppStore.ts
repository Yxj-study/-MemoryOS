import { create } from "zustand";

export type NavPage =
  | "home"
  | "chat"
  | "memories"
  | "time"
  | "me"
  | "timeline"
  | "pastself"
  | "shared"
  | "graph"
  | "favorites"
  | "data"
  | "models"
  | "settings";

export interface RightDrawerPayload {
  kind: "memory" | "graph-node";
  memoryId?: string;
  title?: string;
  detail?: string;
  category?: string;
  memoryIds?: string[];
}

interface AppUIState {
  activePage: NavPage;
  sidebarCollapsed: boolean;
  theme: "light" | "dark";
  fontSize: "sm" | "md" | "lg";
  commandOpen: boolean;
  rightDrawer: RightDrawerPayload | null;
  pendingChatPrompt: string | null;
  activeConversationId: string | null;
  toast: { message: string; tone: "ok" | "error" | "info" } | null;

  setActivePage: (page: NavPage) => void;
  toggleSidebar: () => void;
  setTheme: (theme: "light" | "dark") => void;
  setFontSize: (sz: "sm" | "md" | "lg") => void;
  setCommandOpen: (open: boolean) => void;
  openDrawer: (payload: RightDrawerPayload) => void;
  closeDrawer: () => void;
  setPendingChatPrompt: (text: string | null) => void;
  setActiveConversationId: (id: string | null) => void;
  showToast: (message: string, tone?: "ok" | "error" | "info") => void;
  clearToast: () => void;
}

export const useAppStore = create<AppUIState>((set) => ({
  activePage: "home",
  sidebarCollapsed: false,
  theme: "light",
  fontSize: "md",
  commandOpen: false,
  rightDrawer: null,
  pendingChatPrompt: null,
  activeConversationId: null,
  toast: null,

  setActivePage: (page) => set({ activePage: page }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setTheme: (theme) => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    set({ theme });
  },
  setFontSize: (fontSize) => {
    const root = document.documentElement;
    root.classList.remove("font-sm", "font-md", "font-lg");
    root.classList.add(`font-${fontSize}`);
    set({ fontSize });
  },
  setCommandOpen: (commandOpen) => set({ commandOpen }),
  openDrawer: (rightDrawer) => set({ rightDrawer }),
  closeDrawer: () => set({ rightDrawer: null }),
  setPendingChatPrompt: (pendingChatPrompt) => set({ pendingChatPrompt }),
  setActiveConversationId: (activeConversationId) => set({ activeConversationId }),
  showToast: (message, tone = "info") => set({ toast: { message, tone } }),
  clearToast: () => set({ toast: null }),
}));
