// The page's one conversation, used by this panel and by the mic.
import { socket } from "../../api/socket";
import { player } from "../../audio/speaker";
import { createConversation } from "./conversation";

export const conversation = createConversation(socket, player.interrupt);
