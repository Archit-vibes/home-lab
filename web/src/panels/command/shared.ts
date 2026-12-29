// The page's one conversation, used by this panel and by the mic.
import { socket } from "../../api/socket";
import { player } from "../../audio/speaker";
import { createConversation } from "./conversation";

export const conversation = createConversation(socket, player.interrupt, (url) => {
  // A browser may block this when the last tap was a while ago: the reply has a button too.
  const opened = window.open(url, "_blank");
  if (opened) opened.opener = null;
  return opened !== null;
});
