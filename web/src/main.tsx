import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/figtree";
import "@fontsource/fragment-mono/400.css";
import "./styles.css";
import { App } from "./App";

try {
  const theme = localStorage.getItem("kairos.theme");
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
} catch {
  // storage blocked: start light, the reference look
  document.documentElement.dataset.theme = "light";
}

// Keep the one-time token in memory before the app mounts.
const authParams = new URLSearchParams(window.location.search);
const recovery = authParams.has("reset")
  ? { token: authParams.has("error") ? null : authParams.get("token") }
  : undefined;
if (recovery) history.replaceState(history.state, "", "/#/sign-in?reset=1");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App recovery={recovery} />
  </StrictMode>,
);
