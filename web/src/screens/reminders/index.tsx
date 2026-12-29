import { useCallback, useEffect, useState } from "react";
import type { ScreenDef } from "../../registry";
import { cancelReminder, listReminders, lockedOn, setLockedOn, type Reminder } from "./api";
import { RemindersView } from "./RemindersView";

function Reminders() {
  const [items, setItems] = useState<Reminder[] | null>(null);
  const [locked, setLocked] = useState<boolean | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const failed = useCallback((error: unknown) => {
    setMessage(error instanceof Error ? error.message : "Something went wrong.");
  }, []);
  const load = useCallback(() => {
    listReminders().then(setItems, failed);
  }, [failed]);

  useEffect(() => {
    load();
    lockedOn().then(setLocked, failed);
    const again = setInterval(load, 15_000);
    return () => {
      clearInterval(again);
    };
  }, [load, failed]);

  return (
    <RemindersView
      items={items}
      locked={locked}
      message={message}
      onCancel={(id) => {
        cancelReminder(id).then(
          (done) => {
            setMessage(done.message);
            load();
          },
          (error: unknown) => {
            failed(error);
            load();
          },
        );
      }}
      onLocked={(on) => {
        setLockedOn(on).then(setLocked, failed);
      }}
    />
  );
}

export default { id: "reminders", title: "Reminders", order: 35, component: Reminders } satisfies ScreenDef;
