import { useEffect, useState } from "react";

// A two-route hash router: #/ is the overview, #/copilot is the chat. No dependency needed.

export type Route = "overview" | "copilot";

function parse(hash: string): Route {
  return hash.replace(/^#\/?/, "").split(/[/?]/)[0] === "copilot" ? "copilot" : "overview";
}

export const hrefFor = (route: Route) => (route === "copilot" ? "#/copilot" : "#/");

export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));
  useEffect(() => {
    const onHash = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  return route;
}

/** Go to the overview and bring a card into view (tabs and rail items that map to a card). */
export function showSection(id: string) {
  const go = () => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  if (parse(window.location.hash) !== "overview") {
    window.location.hash = "#/";
    window.setTimeout(go, 60);
  } else go();
}
