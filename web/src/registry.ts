// Screens and panels register themselves (docs/contracts.md section 12), so no one edits a list.
import type { ComponentType } from "react";

export interface ScreenDef {
  id: string;
  title: string;
  order: number;
  component: ComponentType;
}

export type PanelDef = ScreenDef;

/** The default exports of the modules, by `order` then `id`. Throws on a missing default or a repeated id. */
export function collect(modules: Record<string, { default?: ScreenDef }>): ScreenDef[] {
  const found = new Map<string, ScreenDef>();
  for (const [path, module] of Object.entries(modules)) {
    const definition = module.default;
    if (!definition) throw new Error(`${path} has no default export`);
    if (found.has(definition.id)) throw new Error(`${path} repeats the id "${definition.id}"`);
    found.set(definition.id, definition);
  }
  return [...found.values()].sort((a, b) => a.order - b.order || a.id.localeCompare(b.id));
}

export const screens = collect(
  import.meta.glob<{ default?: ScreenDef }>("./screens/*/index.{ts,tsx}", { eager: true }),
);

export const panels: PanelDef[] = collect(
  import.meta.glob<{ default?: PanelDef }>("./panels/*/index.{ts,tsx}", { eager: true }),
);
