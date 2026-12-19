import { useEffect, useState } from "react";

export interface Route { name: "discover" | "section" | "game" | "watchlist" | "library" | "settings"; id?: string }

export function parse(hash: string): Route {
  const p = hash.replace(/^#\/?/, "").split("?")[0].split("/");
  if (p[0] === "section" && p[1]) return { name: "section", id: p[1] };
  if (p[0] === "game" && /^\d+$/.test(p[1] ?? "")) return { name: "game", id: p[1] };
  if (p[0] === "watchlist") return { name: "watchlist" };
  if (p[0] === "library") return { name: "library" };
  if (p[0] === "settings") return { name: "settings" };
  return { name: "discover" };
}

export function useRoute(): Route {
  const [r, setR] = useState(() => parse(location.hash));
  useEffect(() => {
    const on = () => { setR(parse(location.hash)); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return r;
}
export const go = (path: string) => { location.hash = path; };
