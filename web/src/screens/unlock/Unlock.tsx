import { useEffect, useState } from "react";
import { lock } from "../../api/lock";
import { unlockStatus, unlockWithFace, unlockWithPin } from "./api";
import { snapshot, useCamera } from "./camera";
import { UnlockView } from "./UnlockView";

export const whyNot = (error: unknown): string => (error instanceof Error ? error.message : "Something went wrong.");

export function Unlock() {
  const [methods, setMethods] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const face = methods?.includes("face") ?? false;
  const { video, problem } = useCamera(face);

  useEffect(() => {
    unlockStatus().then(
      (status) => {
        setMethods(status.methods);
      },
      (error: unknown) => {
        setMessage(whyNot(error));
      },
    );
  }, []);

  const attempt = (unlock: () => Promise<unknown>) => {
    setBusy(true);
    setMessage(null);
    unlock().then(
      () => {
        lock.set(false);
      },
      (error: unknown) => {
        setMessage(whyNot(error));
        setBusy(false);
      },
    );
  };

  return (
    <UnlockView
      methods={methods}
      busy={busy}
      message={message ?? problem}
      camera={<video ref={video} playsInline muted aria-label="Camera" />}
      onFace={() => {
        attempt(async () => {
          if (!video.current) throw new Error("The camera is not ready yet.");
          return unlockWithFace(await snapshot(video.current));
        });
      }}
      onPin={(pin) => {
        attempt(() => unlockWithPin(pin));
      }}
    />
  );
}
