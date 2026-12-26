import { useEffect, useState } from "react";
import type { PanelDef } from "../../registry";
import { readStats } from "./api";
import { pollStats, type StatsState } from "./poll";
import { StatsView } from "./StatsView";
import "./stats.css";

function ServerStats() {
  const [state, setState] = useState<StatsState | null>(null);
  useEffect(() => pollStats(readStats, setState), []);
  return (
    <div className="stats">
      <h2>Server</h2>
      <StatsView state={state} />
    </div>
  );
}

export default { id: "stats", title: "Server", order: 50, component: ServerStats } satisfies PanelDef;
