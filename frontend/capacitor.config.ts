import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.steamradar.app",
  appName: "Steam Radar",
  webDir: "dist",
  android: { allowMixedContent: true }
};

export default config;
