import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { App } from "./App";

describe("App", () => {
  it("shows the title with no panels", () => {
    expect(renderToStaticMarkup(<App items={[]} />)).toBe("<main><h1>Jarvis</h1></main>");
  });

  it("stacks the panels", () => {
    const panel = { id: "mic", title: "Microphone", order: 1, component: () => <p>listening</p> };
    expect(renderToStaticMarkup(<App items={[panel]} />)).toContain(
      '<section aria-label="Microphone"><p>listening</p></section>',
    );
  });
});
