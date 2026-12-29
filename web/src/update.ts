// After an update of Jarvis, an open page is still the old one. It loads itself again once the server is back.
export interface UpdateDeps {
  subscribe: (listener: (event: { type: string; state?: string }) => void) => unknown;
  version: () => Promise<string>;
  /** False while a reload would lose something, such as typed text. */
  free: () => boolean;
  reload: () => void;
}

export function reloadOnUpdate({ subscribe, version, free, reload }: UpdateDeps): void {
  let mine: string | null = null;
  subscribe((event) => {
    if (event.type !== "state" || event.state !== "open") return;
    version().then(
      (now) => {
        mine ??= now;
        if (now !== mine && free()) reload();
      },
      () => undefined, // asked again at the next connection
    );
  });
}
