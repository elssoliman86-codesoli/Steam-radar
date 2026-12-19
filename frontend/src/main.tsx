import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { getLang, onLang, savedLang, setLang } from "./lib/i18n";
import { Provider } from "./lib/store";

setLang(savedLang(), false);

/** Changing the language redraws the whole app, so dates and numbers are formatted again too. */
function Root() {
  const [lang, setL] = useState(getLang());
  useEffect(() => onLang(setL), []);
  return <Provider key={lang}><App /></Provider>;
}
createRoot(document.getElementById("root")!).render(<Root />);

if ("serviceWorker" in navigator && location.protocol !== "file:") {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => { /* PWA features are optional */ }));
}
