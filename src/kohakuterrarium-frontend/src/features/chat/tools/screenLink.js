/** The way from a tool call to the screen its creature works at; a host without such a view provides none. */

import { inject, provide } from "vue"

import { toolOf } from "@/features/chat/tools/toolDraft"

const SCREEN_LINK_KEY = Symbol("kt-screen-link")
const TOOLS = new Set(["computer_look", "computer_do"])

export function provideScreenLink(open) {
  provide(SCREEN_LINK_KEY, open)
}

export function useScreenLink() {
  return inject(SCREEN_LINK_KEY, null)
}

export const worksAtScreen = (call) => call.kind !== "subagent" && TOOLS.has(toolOf(call.name))
