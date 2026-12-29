// The page's one notices connection, and what a locked page shows of it.
import { useSyncExternalStore } from "react";
import { lock } from "./api/lock";
import type { WebSocketLike } from "./api/socket";
import { player } from "./audio/speaker";
import { createNotices } from "./notices";
import { conversation } from "./panels/command/shared";
import { mic } from "./panels/mic";

export const notices = createNotices({
  create: () => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    return new WebSocket(`${scheme}://${location.host}/api/notices/ws`) as unknown as WebSocketLike;
  },
  lock,
  show: conversation.announce,
  // Behind whatever is being said; at the next tap if the browser blocks sound.
  say: (parts, mime) => {
    player.say(
      parts.map((data) => URL.createObjectURL(new Blob([data], { type: mime }))),
      player.mark(),
    );
  },
  busy: () => mic.get().phase !== "idle",
  storage: typeof sessionStorage === "undefined" ? undefined : sessionStorage,
});

export function connectNotices(): void {
  mic.subscribe(notices.flush);
  notices.connect();
}

export function LockedNotices() {
  const shown = useSyncExternalStore(notices.subscribe, notices.get, notices.get);
  return shown.map((text, at) => (
    <p key={at} role="alert">
      {text}
    </p>
  ));
}
