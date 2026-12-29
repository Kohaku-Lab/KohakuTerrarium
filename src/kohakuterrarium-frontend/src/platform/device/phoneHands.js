/** What the KT app of a phone does for the page beyond showing it; the first page loads without this. */

import { hand, onHand } from "@/platform/device/phoneApp"

export { hand, onHand }

/** Ask for `what` and wait for the event `answer`. */
export const handAndHear = (what, values, answer) =>
  new Promise((resolve) => {
    const stop = onHand(answer, (detail) => {
      stop()
      resolve(detail)
    })
    hand(what, values)
  })

/** What Android says of the notifications of the app, in the words of a browser. */
export const mayNotify = () => hand("can").notices || "denied"

/** Whether the phone has a screen that listens and writes what it hears. */
export const phoneListens = () => hand("can").speak === true

/** The programs the app brings: `[{ name, version, licence, url, text }]`, empty elsewhere. */
export function programsOfApp() {
  if (typeof window.KohakuBridge?.licences !== "function") return []
  try {
    return JSON.parse(window.KohakuBridge.licences())
  } catch {
    return []
  }
}
