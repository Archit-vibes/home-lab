import { useEffect, useState } from "react";
import { socket } from "../../api/socket";
import { listHistory } from "./api";
import { HistoryView } from "./HistoryView";
import { watchHistory, type HistoryState } from "./watch";

export function Recent({ limit }: { limit: number }) {
  const [state, setState] = useState<HistoryState>(null);
  useEffect(() => watchHistory(socket, () => listHistory(limit), setState), [limit]);
  return <HistoryView state={state} />;
}
