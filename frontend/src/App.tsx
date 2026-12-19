import Layout from "./components/Layout";
import WatchModal from "./components/WatchModal";
import { Toasts } from "./components/ui";
import { useRoute } from "./lib/router";
import { useApp } from "./lib/store";
import Discover from "./pages/Discover";
import GamePage from "./pages/Game";
import Library from "./pages/Library";
import Section from "./pages/Section";
import SettingsPage from "./pages/Settings";
import Watchlist from "./pages/Watchlist";

export default function App() {
  const route = useRoute();
  const { query } = useApp();
  return (
    <Layout route={route}>
      {route.name === "discover" && <Discover query={query} />}
      {route.name === "section" && <Section id={route.id!} query={query} />}
      {route.name === "game" && <GamePage id={route.id!} />}
      {route.name === "watchlist" && <Watchlist />}
      {route.name === "library" && <Library />}
      {route.name === "settings" && <SettingsPage />}
      <WatchModal />
      <Toasts />
    </Layout>
  );
}
