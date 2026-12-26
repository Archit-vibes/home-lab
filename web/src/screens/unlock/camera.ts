// The camera of this browser, for face unlock and face set-up. One photo per tap; nothing is kept.
import { useEffect, useRef, useState, type RefObject } from "react";

/** Long side of the photo sent. Keeps the JPEG well under the server's limit. */
export const MAX_SIDE = 1280;
export const NO_CAMERA = "The camera is not available. Allow it for this page, or use your PIN.";

export function fit(width: number, height: number, max: number = MAX_SIDE): { width: number; height: number } {
  const scale = Math.min(1, max / Math.max(width, height, 1));
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

/** A JPEG of what the video shows now. */
export function snapshot(video: HTMLVideoElement): Promise<Blob> {
  const size = fit(video.videoWidth, video.videoHeight);
  const canvas = document.createElement("canvas");
  canvas.width = size.width;
  canvas.height = size.height;
  const context = canvas.getContext("2d");
  if (!context || !size.width || !size.height) return Promise.reject(new Error("The camera is not ready yet."));
  context.drawImage(video, 0, 0, size.width, size.height);
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (photo) => {
        if (photo) resolve(photo);
        else reject(new Error("The photo could not be made."));
      },
      "image/jpeg",
      0.9,
    );
  });
}

/** Runs the front camera into the returned video element while `on`. */
export function useCamera(on: boolean): { video: RefObject<HTMLVideoElement | null>; problem: string | null } {
  const video = useRef<HTMLVideoElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!on) return;
    let stream: MediaStream | null = null;
    let done = false;
    const release = () => {
      for (const track of stream?.getTracks() ?? []) track.stop();
    };
    const start = async () => {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" } });
      if (done || !video.current) {
        release();
        return;
      }
      video.current.srcObject = stream;
      await video.current.play();
      setProblem(null);
    };
    start().catch(() => {
      if (!done) setProblem(NO_CAMERA);
    });
    return () => {
      done = true;
      release();
    };
  }, [on]);
  return { video, problem };
}
