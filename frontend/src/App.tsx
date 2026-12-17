import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { apiFetch, type AppSettings } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { CommandPalette, RightDetailDrawer, Sidebar, ToastBar } from "@/components/Layout";
import { MobileBottomNav, MobileTopBar, useIsMobile } from "@/components/MobileShell";
import { OnboardingModal } from "@/components/OnboardingModal";
import { HomePage } from "@/pages/HomePage";
import { ChatPage } from "@/pages/ChatPage";
import { MemoriesPage } from "@/pages/MemoriesPage";
import { TimelinePage } from "@/pages/TimelinePage";
import { PastSelfPage } from "@/pages/PastSelfPage";
import { SharedMemoriesPage } from "@/pages/SharedMemoriesPage";
import { GraphPage } from "@/pages/GraphPage";
import { FavoritesPage } from "@/pages/FavoritesPage";
import { DataPage } from "@/pages/DataPage";
import { ModelsPage } from "@/pages/ModelsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { MobileTimeHubPage } from "@/pages/MobileTimeHubPage";
import { MobileMePage } from "@/pages/MobileMePage";

export default function App() {
  const { activePage, setTheme, setFontSize } = useAppStore();
  const isMobile = useIsMobile();
  const [onboardingDismissed, setOnboardingDismissed] = useState(false);
  const [forceOnboarding, setForceOnboarding] = useState(false);

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => apiFetch<AppSettings>("/api/v1/settings"),
  });

  useEffect(() => {
    if (!settings) return;
    setTheme(settings.appearance.theme);
    setFontSize(settings.appearance.font_size);
  }, [settings, setTheme, setFontSize]);

  const showOnboarding =
    forceOnboarding || (settings !== undefined && !settings.onboarding_completed && !onboardingDismissed);

  const renderPage = () => {
    switch (activePage) {
      case "home":
        return <HomePage />;
      case "chat":
        return <ChatPage />;
      case "memories":
        return <MemoriesPage />;
      case "time":
        return <MobileTimeHubPage />;
      case "me":
        return <MobileMePage />;
      case "timeline":
        return <TimelinePage />;
      case "pastself":
        return <PastSelfPage />;
      case "shared":
        return <SharedMemoriesPage />;
      case "graph":
        return <GraphPage />;
      case "favorites":
        return <FavoritesPage />;
      case "data":
        return <DataPage />;
      case "models":
        return <ModelsPage />;
      case "settings":
        return <SettingsPage onReopenOnboarding={() => setForceOnboarding(true)} />;
      default:
        return <HomePage />;
    }
  };

  return (
    <div className="h-screen w-screen flex flex-col md:flex-row bg-canvas text-ink overflow-hidden">
      {isMobile ? <MobileTopBar /> : <Sidebar settings={settings} />}

      <main className="flex-1 min-w-0 min-h-0 overflow-y-auto">
        <AnimatePresence mode="wait">
          <motion.div
            key={activePage}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -3 }}
            transition={{ duration: 0.16, ease: "easeOut" }}
            className={activePage === "chat" ? "h-full" : "min-h-full"}
          >
            {renderPage()}
          </motion.div>
        </AnimatePresence>
      </main>

      {isMobile && <MobileBottomNav />}
      <RightDetailDrawer />
      <CommandPalette />
      <ToastBar />

      <OnboardingModal
        open={showOnboarding}
        onClose={() => {
          setOnboardingDismissed(true);
          setForceOnboarding(false);
        }}
      />
    </div>
  );
}
