import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AppView } from "./App";

const panel = { id: "mic", title: "Microphone", order: 1, component: () => <p>listening</p> };
const notes = { id: "notes", title: "Notes", order: 1, component: () => <p>all notes</p> };
const unlock = { id: "unlock", title: "Unlock", order: 2, component: () => <p>enter PIN</p> };

describe("AppView", () => {
  it("shows the title with no panels or screens", () => {
    expect(renderToStaticMarkup(<AppView items={[]} views={[]} />)).toBe("<main><header><h1>Jarvis</h1></header></main>");
  });

  it("stacks the panels under a menu of the screens, without unlock", () => {
    const page = renderToStaticMarkup(<AppView items={[panel]} views={[notes, unlock]} />);
    expect(page).toContain('<section aria-label="Microphone"><p>listening</p></section>');
    expect(page).toContain('<a href="#notes">Notes</a>');
    expect(page).not.toContain("#unlock");
    expect(page).not.toContain("all notes");
  });

  it("shows the chosen screen instead of the panels", () => {
    const page = renderToStaticMarkup(<AppView items={[panel]} views={[notes]} current="notes" />);
    expect(page).toContain("all notes");
    expect(page).not.toContain("listening");
  });

  it("shows the panels for an unknown screen", () => {
    expect(renderToStaticMarkup(<AppView items={[panel]} views={[notes]} current="gone" />)).toContain("listening");
  });

  it("says Locked, and nothing else, without an unlock screen", () => {
    const page = renderToStaticMarkup(<AppView items={[panel]} views={[notes]} current="notes" locked />);
    expect(page).toBe("<main><h1>Jarvis</h1><p>Locked.</p></main>");
  });

  it("shows the unlock screen when locked", () => {
    expect(renderToStaticMarkup(<AppView items={[panel]} views={[notes, unlock]} locked />)).toContain("enter PIN");
  });

  it("warns about a test service, locked or not", () => {
    for (const locked of [false, true]) {
      const page = renderToStaticMarkup(<AppView items={[]} views={[unlock]} locked={locked} testServices />);
      expect(page).toContain('role="alert"');
    }
    expect(renderToStaticMarkup(<AppView items={[]} views={[]} />)).not.toContain('role="alert"');
  });
});
