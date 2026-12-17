import { useEffect, useState } from "react";
import { BookOpen, Clock, Home, MessageCircle, Moon, Search, Sun, User, Wifi, WifiOff } from "lucide-react";
import { useAppStore, type NavPage } from "@/store/useAppStore";
import { ShiyiLogo } from "@/components/BrandArt";
import { getResolvedEngineMode } from "@/lib/api";
import { loadSyncPairing } from "@/engine/platform";

export function useIsMobile(breakpoint = 768): boolean {
  const [isMobile, setIsMobile] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth < breakpoint : false
  );

  useEffect(() => {
    const mq = window.matchMedia(`(max-width: ${breakpoint - 1}px)`);
    const update = () => setIsMobile(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, [breakpoint]);

  return isMobile;
}

export function MobileTopBar() {
  const { theme, setTheme, setCommandOpen } = useAppStore();
  const mode = getResolvedEngineMode();
  const pairing = loadSyncPairing();

  return (
    <header
      className="h-13 px-4 bg-surface/95 backdrop-blur-md border-b border-border flex items-center justify-between shrink-0 pt-[env(safe-area-inset-top)]"
      data-testid="mobile-topbar"
    >
      <div className="flex items-center gap-2">
        <ShiyiLogo size={26} />
        <div>
          <div className="text-sm font-serif font-semibold text-ink leading-tight">拾忆</div>
          <div className="text-[10px] text-ink-subtle flex items-center gap-1">
            {mode === "standalone-local" ? (
              <>
                <WifiOff className="w-2.5 h-2.5 text-autumn" />
                <span>{pairing ? "独立离线 · 已配对电脑" : "本机独立运行"}</span>
              </>
            ) : (
              <>
                <Wifi className="w-2.5 h-2.5 text-accent" />
                <span>本机引擎已连接</span>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1.5">
        <button
          onClick={() => setCommandOpen(true)}
          aria-label="搜索记忆"
          className="p-2 rounded-xl text-ink-muted hover:text-ink hover:bg-card transition-colors"
        >
          <Search className="w-4 h-4" />
        </button>
        <button
          onClick={() => setTheme(theme === "light" ? "dark" : "light")}
          aria-label="切换主题"
          data-testid="mobile-theme-toggle"
          className="p-2 rounded-xl text-ink-muted hover:text-ink hover:bg-card transition-colors"
        >
          {theme === "light" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
        </button>
      </div>
    </header>
  );
}

const TIME_SUBPAGES: NavPage[] = ["time", "pastself", "timeline", "shared", "graph"];
const ME_SUBPAGES: NavPage[] = ["me", "models", "data", "settings", "favorites"];

export function MobileBottomNav() {
  const { activePage, setActivePage } = useAppStore();

  const isTimeActive = TIME_SUBPAGES.includes(activePage);
  const isMeActive = ME_SUBPAGES.includes(activePage);

  return (
    <nav
      className="bg-surface/95 backdrop-blur-md border-t border-border px-2 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] shrink-0 z-30"
      data-testid="mobile-bottom-nav"
    >
      <div className="grid grid-cols-5 items-end max-w-md mx-auto">
        <button
          onClick={() => setActivePage("home")}
          data-testid="mobile-nav-home"
          className={`flex flex-col items-center gap-0.5 py-1 transition-colors ${
            activePage === "home" ? "text-accent" : "text-ink-muted"
          }`}
        >
          <Home className="w-5 h-5" />
          <span className="text-[11px] font-medium">首页</span>
        </button>

        <button
          onClick={() => setActivePage("memories")}
          data-testid="mobile-nav-memories"
          className={`flex flex-col items-center gap-0.5 py-1 transition-colors ${
            activePage === "memories" ? "text-accent" : "text-ink-muted"
          }`}
        >
          <BookOpen className="w-5 h-5" />
          <span className="text-[11px] font-medium">记忆</span>
        </button>

        {/* Elevated Center Chat Button */}
        <button
          onClick={() => setActivePage("chat")}
          data-testid="mobile-nav-chat"
          className="flex flex-col items-center -mt-5"
        >
          <span
            className={`w-12 h-12 rounded-full flex items-center justify-center shadow-soft border-4 border-surface transition-transform active:scale-95 ${
              activePage === "chat"
                ? "bg-accent text-accent-fg"
                : "bg-gradient-to-br from-accent to-autumn text-white"
            }`}
          >
            <MessageCircle className="w-5 h-5" />
          </span>
          <span className={`text-[11px] font-medium mt-0.5 ${activePage === "chat" ? "text-accent" : "text-ink-muted"}`}>
            对话
          </span>
        </button>

        <button
          onClick={() => setActivePage("time")}
          data-testid="mobile-nav-time"
          className={`flex flex-col items-center gap-0.5 py-1 transition-colors ${
            isTimeActive ? "text-accent" : "text-ink-muted"
          }`}
        >
          <Clock className="w-5 h-5" />
          <span className="text-[11px] font-medium">时光</span>
        </button>

        <button
          onClick={() => setActivePage("me")}
          data-testid="mobile-nav-me"
          className={`flex flex-col items-center gap-0.5 py-1 transition-colors ${
            isMeActive ? "text-accent" : "text-ink-muted"
          }`}
        >
          <User className="w-5 h-5" />
          <span className="text-[11px] font-medium">我的</span>
        </button>
      </div>
    </nav>
  );
}
