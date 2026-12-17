import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "app.memoryos.shiyi",
  appName: "拾忆",
  webDir: "dist",
  plugins: {
    CapacitorHttp: {
      // Native Android/iOS HTTP bypasses WebView CORS when calling user-configured LLM APIs (GLM/DeepSeek/Qwen)
      enabled: true,
    },
  },
  server: {
    // Allow optional local-LAN HTTP sync with user's paired desktop PC over home Wi-Fi
    cleartext: true,
    androidScheme: "https",
  },
  android: {
    allowMixedContent: true,
    backgroundColor: "#f7f5f0",
  },
  ios: {
    contentInset: "automatic",
    backgroundColor: "#f7f5f0",
  },
};

export default config;
