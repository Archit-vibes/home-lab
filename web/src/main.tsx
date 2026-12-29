import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { lock } from "./api/lock";
import { request } from "./api/client";
import { socket } from "./api/socket";
import { App } from "./App";
import { player } from "./audio/speaker";
import { briefOnUnlock, post } from "./briefing";
import { connectNotices } from "./noticesPage";
import { conversation } from "./panels/command/shared";
import { reloadOnUpdate } from "./update";
import "./styles.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
briefOnUnlock({ lock, post, show: conversation.announce, mark: player.mark, say: player.say });
reloadOnUpdate({
  subscribe: (listener) => socket.subscribe(listener),
  version: async () => (await request<{ version: string }>("/api/health")).version,
  free: () => !conversation.get().draft,
  reload: () => {
    location.reload();
  },
});
socket.connect();
connectNotices();
