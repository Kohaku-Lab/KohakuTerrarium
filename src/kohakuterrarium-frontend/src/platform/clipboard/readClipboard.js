import { onThisPhone, readPhoneClipboard } from "@/platform/device/phoneApp"

/**
 * The text of the clipboard. Call it from a click. Throws where the browser does not give it,
 * as on a plain-HTTP address of another computer.
 */
export async function readClipboard() {
  if (onThisPhone()) return readPhoneClipboard()
  const clipboard = globalThis.navigator?.clipboard
  if (!clipboard?.readText) throw new Error("the clipboard is unavailable")
  return clipboard.readText()
}
