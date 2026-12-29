import { useEffect, useSyncExternalStore } from "react";
import { authStatus } from "../../api/client";
import { socket } from "../../api/socket";
import { clipSource, record } from "../../audio/recorder";
import { player } from "../../audio/speaker";
import type { PanelDef } from "../../registry";
import { conversation } from "../command/shared";
import { createMic } from "./mic";
import { MicView } from "./MicView";
import "./mic.css";

export const mic = createMic({
  socket,
  conversation,
  record,
  quiet: player.interrupt,
  source: clipSource,
  clipSeconds: async () => (await authStatus()).clip_seconds,
});

function MicPanel() {
  const state = useSyncExternalStore(mic.subscribe, mic.get, mic.get);
  const speaking = useSyncExternalStore(player.subscribe, player.speaking, player.speaking);
  // Leaving the panel turns the microphone off.
  useEffect(() => mic.cancel, []);
  return <MicView state={state} speaking={speaking} onTap={() => void mic.tap()} />;
}

export default { id: "mic", title: "Microphone", order: 15, component: MicPanel } satisfies PanelDef;
