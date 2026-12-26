// With `session.ask_face_on_reload` the page locks itself when it is opened (contracts section 14).
import type { ClientDeps } from "../../api/client";
import { lock as sharedLock, type Lock } from "../../api/lock";
import { lockNow, unlockStatus } from "./api";

export async function lockOnLoad(deps?: ClientDeps, lock: Lock = sharedLock): Promise<void> {
  try {
    const status = await unlockStatus(deps);
    if (!status.unlocked) lock.set(true);
    else if (status.reauth_on_load) {
      lock.set(true);
      await lockNow(deps);
    }
  } catch {
    // Jarvis cannot be reached: the connection shows that.
  }
}
