// It sits under the box and the mic, so that on a short screen it does not push them out of sight.
import { useSyncExternalStore } from "react";
import { socket } from "../../api/socket";
import type { PanelDef } from "../../registry";
import { personalityApi } from "./api";
import { activeOf, createPersonalities } from "./personalities";
import { PersonalityView } from "./PersonalityView";
import "./personality.css";

const personalities = createPersonalities(socket, personalityApi);

// The colours are for the whole page, so they stay when another screen is open.
personalities.subscribe(() => {
  document.documentElement.dataset.theme = activeOf(personalities.get())?.theme ?? "";
});

function PersonalityPanel() {
  const state = useSyncExternalStore(personalities.subscribe, personalities.get, personalities.get);
  return <PersonalityView state={state} onSelect={(id) => void personalities.select(id)} />;
}

export default { id: "personality", title: "Personality", order: 17, component: PersonalityPanel } satisfies PanelDef;
