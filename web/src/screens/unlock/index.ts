import type { ScreenDef } from "../../registry";
import { lockOnLoad } from "./reload";
import { Unlock } from "./Unlock";
import "./unlock.css";

// The registry loads every screen when the page opens, which is when this check belongs.
if (typeof window !== "undefined") void lockOnLoad();

export default { id: "unlock", title: "Unlock", order: 100, component: Unlock } satisfies ScreenDef;
