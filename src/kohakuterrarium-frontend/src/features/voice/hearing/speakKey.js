/** The keys that speak into the message box. */

import { isMacPlatform } from "@/platform/desktop/accelerator"

const LATIN = /^[a-z]$/i

/**
 * Their accelerator text on this computer. macOS takes Control+Shift+Space for its input
 * sources, and tells a page of no key let go while Command is held.
 */
export const speakKey = () => (isMacPlatform() ? "Control+Shift+V" : "Control+Shift+Space")

/** Whether `event` is a press of them; V is where the layout has it, else where it is on a Latin one. */
export function isSpeakKey(event) {
  if (!event.ctrlKey || !event.shiftKey || event.altKey || event.metaKey) return false
  if (!isMacPlatform()) return event.code === "Space"
  return LATIN.test(event.key) ? event.key.toLowerCase() === "v" : event.code === "KeyV"
}
