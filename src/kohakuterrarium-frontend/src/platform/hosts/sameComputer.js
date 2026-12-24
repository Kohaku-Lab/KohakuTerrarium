import { hasDesktopHost } from "@/platform/desktop/hostBridge.js"
import { pageOrigin } from "@/platform/hosts/pageOrigin"

const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]"])

/** Whether the browser runs on the computer that runs KT, as far as its address says. */
export const sameComputer = (address) => {
  try {
    return LOOPBACK.has(new URL(address).hostname)
  } catch {
    return false
  }
}

/** The same for the chosen server; the desktop window is always beside its own KT. */
export const besideServer = (host) =>
  sameComputer(host?.url || pageOrigin()) || (!host && hasDesktopHost())
