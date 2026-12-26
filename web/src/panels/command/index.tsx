import { useSyncExternalStore } from "react";
import { socket } from "../../api/socket";
import type { PanelDef } from "../../registry";
import { CommandView } from "./CommandView";
import { createConversation } from "./conversation";

const conversation = createConversation(socket);

function Command() {
  const state = useSyncExternalStore(conversation.subscribe, conversation.get, conversation.get);
  return (
    <CommandView
      state={state}
      onDraft={conversation.setDraft}
      onSubmit={conversation.submit}
      onAnswer={conversation.answer}
    />
  );
}

export default { id: "command", title: "Command", order: 10, component: Command } satisfies PanelDef;
