import { Recent } from "../../panels/history/Recent";
import type { ScreenDef } from "../../registry";

function History() {
  return <Recent limit={200} />;
}

export default { id: "history", title: "History", order: 25, component: History } satisfies ScreenDef;
