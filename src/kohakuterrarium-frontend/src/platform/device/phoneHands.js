/** What the KT app of a phone does for the page beyond showing it; the first page loads without this. */

import { appHands } from "@/platform/device/phoneApp"

/**
 * Ask the app for something of the phone (`AtHand.java` has the list): what it answers at
 * once. What takes longer it tells with an event, see `onHand`.
 */
export function hand(what, values = {}) {
  if (!appHands()) return {}
  try {
    return JSON.parse(window.KohakuBridge.hand(what, JSON.stringify(values))) || {}
  } catch {
    return {}
  }
}

/** Call `heard(detail)` each time the app tells of `what`. Returns the end of it. */
export function onHand(what, heard) {
  const listen = ({ detail }) => detail?.what === what && heard(detail.detail || {})
  window.addEventListener("kt-hand", listen)
  return () => window.removeEventListener("kt-hand", listen)
}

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
