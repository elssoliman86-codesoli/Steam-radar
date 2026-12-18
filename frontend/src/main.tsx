import { createRoot } from "react-dom/client";
import App from "./App";
import { Provider } from "./lib/store";

createRoot(document.getElementById("root")!).render(<Provider><App /></Provider>);

if ("serviceWorker" in navigator && location.protocol !== "file:") {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => { /* PWA features are optional */ }));
}
