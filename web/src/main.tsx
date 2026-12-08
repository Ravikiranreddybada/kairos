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

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
