import { useCallback, useEffect, useRef, useState } from "react";
import { lock } from "../../api/lock";
import { clipSource } from "../../audio/recorder";
import { lockNow, unlockStatus } from "../unlock/api";
import { snapshot, useCamera } from "../unlock/camera";
import { whyNot } from "../unlock/Unlock";
import { cancelEnrolment, finishEnrolment, sendSample, startEnrolment, voicePrompts, type Prompts } from "./api";
import { recordClip, type ClipRecording } from "./clip";
import { SetupView, type Active } from "./SetupView";

export function Setup() {
  const [pin, setPin] = useState("");
  const [active, setActive] = useState<Active | null>(null);
  const [voice, setVoice] = useState<Prompts | null>(null);
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const clip = useRef<ClipRecording | null>(null);
  const seconds = useRef(30);
  const open = useRef(false);
  const { video, problem } = useCamera(active?.kind === "face");

  const show = useCallback((error: unknown) => {
    setMessage(whyNot(error));
  }, []);
  const loadPrompts = useCallback(() => {
    voicePrompts().then(setVoice, show);
  }, [show]);

  useEffect(() => {
    open.current = true;
    loadPrompts();
    unlockStatus().then((status) => {
      seconds.current = status.clip_seconds;
    }, show);
    return () => {
      open.current = false;
      void clip.current?.stop(); // releases the microphone when the screen is left
      clip.current = null;
    };
  }, [loadPrompts, show]);

  /** One step at a time, with its failure shown. */
  const step = (work: () => Promise<void>) => {
    setBusy(true);
    setMessage(null);
    work()
      .catch(show)
      .finally(() => {
        setBusy(false);
      });
  };

  const send = async (to: Active, data: Blob) => {
    const { count } = await sendSample(to.id, data, clipSource());
    setActive({ ...to, count });
  };

  const stopRecording = (to: Active) => {
    const current = clip.current;
    if (!current) return;
    clip.current = null;
    setRecording(false);
    step(async () => {
      await send(to, await current.stop());
    });
  };

  return (
    <SetupView
      pin={pin}
      active={active}
      voice={voice}
      busy={busy}
      recording={recording}
      message={message ?? problem}
      camera={<video ref={video} playsInline muted aria-label="Camera" />}
      onPin={setPin}
      onStart={(kind) => {
        step(async () => {
          const started = await startEnrolment(kind, pin);
          setPin("");
          setActive({ ...started, kind, count: 0 });
        });
      }}
      onPhoto={() => {
        if (!active) return;
        step(async () => {
          if (!video.current) throw new Error("The camera is not ready yet.");
          await send(active, await snapshot(video.current));
        });
      }}
      onRecord={() => {
        if (!active) return;
        if (clip.current) {
          stopRecording(active);
          return;
        }
        step(async () => {
          const started = await recordClip(seconds.current, () => {
            stopRecording(active);
          });
          if (!open.current) {
            await started.stop(); // the screen was left while the microphone was opening
            return;
          }
          clip.current = started;
          setRecording(true);
        });
      }}
      onFinish={() => {
        if (!active) return;
        step(async () => {
          const { saved } = await finishEnrolment(active.id);
          setActive(null);
          setMessage(`Saved ${String(saved)}.`);
          loadPrompts();
        });
      }}
      onCancel={() => {
        if (!active) return;
        step(async () => {
          setActive(null);
          await cancelEnrolment(active.id);
        });
      }}
      onLock={() => {
        lockNow().then(() => {
          lock.set(true);
        }, show);
      }}
    />
  );
}
