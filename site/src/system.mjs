/**
 * The system of a visitor: "android", "ios", "windows", "macos", "linux" or "".
 * `touch` is a touch screen, `finger` that the main pointer is one and nothing hovers.
 * A phone that asks for the desktop site calls itself Linux, and an iPad a Mac.
 */
export function systemOf({ agent, touch, finger }) {
  if (/iPhone|iPad/.test(agent) || (/Mac/.test(agent) && touch)) return 'ios'
  if (/Android/.test(agent) || (/Linux/.test(agent) && touch && finger)) return 'android'
  return /Windows/.test(agent) ? 'windows' : /Mac/.test(agent) ? 'macos' : /Linux/.test(agent) ? 'linux' : ''
}

/** For a script inside a page: `system` as above, and `own`, the same with "phone" for both phones. */
export const SYSTEM = `${systemOf}
const system = systemOf({ agent: navigator.userAgent, touch: navigator.maxTouchPoints > 0, finger: matchMedia("(pointer: coarse) and (hover: none)").matches })
const own = system === "ios" || system === "android" ? "phone" : system`
