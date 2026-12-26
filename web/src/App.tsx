import { panels, type PanelDef } from "./registry";

export function App({ items = panels }: { items?: readonly PanelDef[] }) {
  return (
    <main>
      <h1>Jarvis</h1>
      {items.map(({ id, title, component: Panel }) => (
        <section key={id} aria-label={title}>
          <Panel />
        </section>
      ))}
    </main>
  );
}
