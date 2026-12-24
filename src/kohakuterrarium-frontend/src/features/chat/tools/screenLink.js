/** The way from a tool call to the screen its creature works at; a host without such a view provides none. */

import { inject, provide } from "vue"

import { argsOf } from "@/features/chat/tools/toolArgs"
import { toolOf } from "@/features/chat/tools/toolDraft"

const SCREEN_LINK_KEY = Symbol("kt-screen-link")
const COMPUTER_TOOLS = new Set(["computer_look", "computer_do"])
const BROWSER = "browser"

/**
 * `link` is `{ open(place), pathOf(place) }`: the first shows the screen beside the chat, the
 * second is the address of its live pictures, empty while it is shown there or none can be had.
 */
export function provideScreenLink(link) {
  provide(SCREEN_LINK_KEY, link)
}

export function useScreenLink() {
  return inject(SCREEN_LINK_KEY, null)
}

export const inBrowser = (call) => toolOf(call.name).startsWith(`${BROWSER}_`)

export const worksAtScreen = (call) =>
  call.kind !== "subagent" && (COMPUTER_TOOLS.has(toolOf(call.name)) || inBrowser(call))

/** The place a call names, empty for the first one the creature has. */
export function placeOf(call) {
  if (inBrowser(call)) return BROWSER
  const place = argsOf(call)?.place
  return typeof place === "string" ? place : ""
}
