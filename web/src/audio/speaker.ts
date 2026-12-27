// The page's one player, unlocked by the first tap or key press on the page.
import { socket } from "../api/socket";
import { createPlayer } from "./player";

export const player = createPlayer({
  subscribe: (listener) => socket.subscribe(listener),
  createElement: () => new Audio(),
  createUrl: (data, mime) => URL.createObjectURL(new Blob([data], { type: mime })),
  revokeUrl: (url) => {
    URL.revokeObjectURL(url);
  },
});

// iOS Safari lets audio start only from a gesture. A click is one, also on a button or the Enter key.
if (typeof document !== "undefined") {
  document.addEventListener("click", player.unlock, true);
}
