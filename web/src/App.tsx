import { useEffect, useState, useSyncExternalStore } from "react";
import { authStatus } from "./api/client";
import { lock } from "./api/lock";
import { lockNow } from "./screens/unlock/api";
import { LockedNotices } from "./noticesPage";
import { panels, screens, type PanelDef, type ScreenDef } from "./registry";

/** The screen shown while locked; it is not in the menu. Wave 2 adds it. */
const UNLOCK = "unlock";

export interface AppViewProps {
  items?: readonly PanelDef[];
  views?: readonly ScreenDef[];
  /** The id of the open screen; anything else shows the panels. */
  current?: string;
  locked?: boolean;
  /** True when the server talks to a test service in place of the real one. */
  testServices?: boolean;
  /** Shown as a Lock button on every unlocked screen. */
  onLock?: () => void;
}

export function AppView({
  items = panels,
  views = screens,
  current = "",
  locked = false,
  testServices = false,
  onLock,
}: AppViewProps) {
  const warning = testServices && <p role="alert">Test service: the Google account here is not a real one.</p>;
  if (locked) {
    const Unlock = views.find((view) => view.id === UNLOCK)?.component;
    return (
      <main>
        <h1>Jarvis</h1>
        {warning}
        {Unlock ? <Unlock /> : <p>Locked.</p>}
      </main>
    );
  }
  const menu = views.filter((view) => view.id !== UNLOCK);
  const open = menu.find((view) => view.id === current);
  return (
    <main>
      <header>
        <h1>Jarvis</h1>
        {onLock && (
          <button type="button" onClick={onLock}>
            Lock
          </button>
        )}
      </header>
      {warning}
      {menu.length > 0 && (
        <nav>
          <a href="#" aria-current={open ? undefined : "page"}>
            Home
          </a>
          {menu.map((view) => (
            <a key={view.id} href={`#${view.id}`} aria-current={view === open ? "page" : undefined}>
              {view.title}
            </a>
          ))}
        </nav>
      )}
      {open ? (
        <section aria-label={open.title}>
          <h2>{open.title}</h2>
          <open.component />
        </section>
      ) : (
        items.map(({ id, title, component: Panel }) => (
          <section key={id} aria-label={title}>
            <Panel />
          </section>
        ))
      )}
    </main>
  );
}

const onHashChange = (listener: () => void) => {
  window.addEventListener("hashchange", listener);
  return () => {
    window.removeEventListener("hashchange", listener);
  };
};

const lockPage = () => {
  lockNow().then(
    () => {
      lock.set(true);
    },
    () => undefined, // not reached: the page stays unlocked, as the server is
  );
};

export function App() {
  const current = useSyncExternalStore(onHashChange, () => window.location.hash.slice(1));
  const locked = useSyncExternalStore(lock.subscribe, lock.get);
  const [testServices, setTestServices] = useState(false);
  useEffect(() => {
    authStatus().then(
      (status) => {
        setTestServices(status.test_services);
      },
      () => undefined, // the socket shows that Jarvis cannot be reached
    );
  }, []);
  return (
    <>
      {locked && <LockedNotices />}
      <AppView current={current} locked={locked} testServices={testServices} onLock={lockPage} />
    </>
  );
}
