// Adding and removing: the list is read again afterwards, and a refusal is shown in the server's words.

/** Returns whether the change was made. */
export async function change(run: () => Promise<void>, refresh: () => void, tell: (problem: string) => void) {
  tell("");
  try {
    await run();
  } catch (error) {
    tell(error instanceof Error ? error.message : "That did not work.");
    return false;
  }
  refresh();
  return true;
}
