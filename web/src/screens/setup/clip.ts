// One spoken sample: recorded into memory, stopped by the person or at the server's time limit.
import { record as recordParts } from "../../audio/recorder";

export interface ClipRecording {
  /** Ends the recording and gives the whole clip. */
  stop: () => Promise<Blob>;
}

export async function recordClip(
  seconds: number,
  onTimeUp: () => void,
  record: typeof recordParts = recordParts,
): Promise<ClipRecording> {
  const parts: Blob[] = [];
  const recording = await record((part) => parts.push(part));
  const timer = setTimeout(onTimeUp, seconds * 1000);
  return {
    stop: async () => {
      clearTimeout(timer);
      await recording.stop();
      return new Blob(parts, { type: recording.mime });
    },
  };
}
