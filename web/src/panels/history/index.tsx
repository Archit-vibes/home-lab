import type { PanelDef } from "../../registry";
import { Recent } from "./Recent";

function RecentPanel() {
  return (
    <>
      <h2>Recent commands</h2>
      <Recent limit={5} />
    </>
  );
}

export default { id: "history", title: "Recent commands", order: 40, component: RecentPanel } satisfies PanelDef;
