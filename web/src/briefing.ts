// The morning briefing: asked for after each unlock. The server answers with it once a day (skills/briefing).
import { request } from "./api/client";
import type { Lock } from "./api/lock";

export interface BriefingDeps {
  lock: Lock;
  post: <T>(path: string) => Promise<T>;
  show: (text: string) => void;
  mark: () => number;
  say: (urls: readonly string[], mark: number) => void;
}

export const post = <T>(path: string): Promise<T> => request<T>(path, { method: "POST" });

async function brief({ lock, post, show, mark, say }: BriefingDeps): Promise<void> {
  const since = mark();
  const { text } = await post<{ text: string | null }>("/api/skills/briefing/due");
  if (!text || lock.get()) return;
  show(text);
  const { audio } = await post<{ audio: string[] }>("/api/skills/briefing/audio");
  if (!lock.get()) say(audio.map((wav) => `data:audio/wav;base64,${wav}`), since);
}

/** An unlock is the lock going from on to off. */
export function briefOnUnlock(deps: BriefingDeps): () => void {
  return deps.lock.subscribe(() => {
    if (!deps.lock.get()) brief(deps).catch(() => undefined); // no briefing is no harm
  });
}
