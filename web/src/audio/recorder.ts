// Records from the microphone in this browser, for spoken commands and for voice set-up
// (docs/contracts.md section 14). Nothing is stored: the parts are handed to the caller.
import type { ClipSource } from "../api/types";

/** What Jarvis accepts, in the order tried: webm from Chrome and Firefox, mp4 (AAC) from Safari. */
const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
/** A WebSocket message of 1 MiB or more closes the connection. */
export const MAX_PART_BYTES = 512 * 1024;
const SLICE_MS = 250;

export interface Recording {
  mime: string;
  /** Ends the recording and resolves once the last part has been handed over. */
  stop: () => Promise<void>;
}

/** Null when this browser can record neither webm nor mp4. */
export function pickType(supports: (type: string) => boolean): string | null {
  return TYPES.find(supports) ?? null;
}

export function splitParts(part: Blob, size: number = MAX_PART_BYTES): Blob[] {
  const parts: Blob[] = [];
  for (let at = 0; at < part.size; at += size) parts.push(part.slice(at, at + size));
  return parts;
}

export function clipSource(userAgent: string = navigator.userAgent): ClipSource {
  return /Android|iPhone|iPad|iPod|Mobile/i.test(userAgent) ? "phone" : "laptop";
}

/** Starts recording. Rejects when there is no microphone, no permission or no usable format. */
export async function record(onPart: (part: Blob) => void): Promise<Recording> {
  const type = pickType((candidate) => MediaRecorder.isTypeSupported(candidate));
  if (type === null) throw new Error("This browser cannot record a format Jarvis reads.");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const release = () => {
    for (const track of stream.getTracks()) track.stop();
  };
  try {
    const recorder = new MediaRecorder(stream, { mimeType: type });
    recorder.ondataavailable = ({ data }) => {
      for (const part of splitParts(data)) onPart(part);
    };
    const stopped = new Promise<void>((resolve) => {
      recorder.onstop = () => {
        release();
        resolve();
      };
    });
    recorder.start(SLICE_MS);
    return {
      mime: type,
      stop: () => {
        if (recorder.state !== "inactive") recorder.stop();
        return stopped;
      },
    };
  } catch (error) {
    release();
    throw error;
  }
}
