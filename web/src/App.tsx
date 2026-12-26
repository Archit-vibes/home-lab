import { useSyncExternalStore } from "react";
import { lock } from "./api/lock";
import { panels, screens, type PanelDef, type ScreenDef } from "./registry";

/** The screen shown while locked; it is not in the menu. Wave 2 adds it. */
const UNLOCK = "unlock";

export interface AppViewProps {
  items?: readonly PanelDef[];
  views?: readonly ScreenDef[];
  /** The id of the open screen; anything else shows the panels. */
  current?: string;
  locked?: boolean;
}

export function AppView({ items = panels, views = screens, current = "", locked = false }: AppViewProps) {
  if (locked) {
    const Unlock = views.find((view) => view.id === UNLOCK)?.component;
    return (
      <main>
        <h1>Jarvis</h1>
        {Unlock ? <Unlock /> : <p>Locked.</p>}
      </main>
    );
  }
  const menu = views.filter((view) => view.id !== UNLOCK);
  const open = menu.find((view) => view.id === current);
  return (
    <main>
      <h1>Jarvis</h1>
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

export function App() {
  const current = useSyncExternalStore(onHashChange, () => window.location.hash.slice(1));
  const locked = useSyncExternalStore(lock.subscribe, lock.get);
  return <AppView current={current} locked={locked} />;
}
