import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { draftKeyFor } from "@/features/session/chat/drafts"
import { followJoined } from "@/features/shell/tabs/kinds/followJoined"
import { registerTabKind } from "@/features/shell/tabs/store/tabKindRegistry"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const member = (name, more = {}) => ({ name, creature_id: `id-${name}`, ...more })
const JOINED = {
  id: "team",
  config_name: "team",
  type: "terrarium",
  creatures: [member("anna"), member("otto")],
  channels: [{ name: "trip" }],
}

/** Two open tabs, `solo` (otto alone) and `team` (at anna), with `front` before the reader. */
function open(front) {
  const tabs = useTabsStore()
  for (const target of ["solo", "team"]) {
    tabs.openTab({ kind: "attach", id: `attach:${target}`, target, config_name: target })
  }
  useChatStore("team").openTab("anna")
  tabs.activateTab(`attach:${front}`)
  return tabs
}

describe("a tab whose session was joined to another one", () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    registerTabKind({ kind: "attach", component: { template: "<div />" } })
  })

  it.each([
    ["the creature it was at", { at: "otto" }, "otto"],
    ["the creature that took another name", { at: "general", id: "id-otto" }, "otto"],
    ["the root under its key", { at: "otto", root: true }, "root"],
    ["the channel it was at", { at: "ch:trip" }, "ch:trip"],
    ["the creature of its name, never shown since the page was loaded", { name: "otto" }, "otto"],
    ["what is there, when nothing tells where it was", {}, "anna"],
  ])("opens at %s", (_, { at, id, root, name }, place) => {
    const tabs = open("solo")
    if (at) useChatStore("solo").openTab(at)
    if (at) localStorage.setItem(draftKeyFor("solo", at), "half a thought")
    if (name) tabs.byId["attach:solo"].config_name = name
    const before = id ? { creatures: [{ name: at, creature_id: id }] } : null
    const creatures = [member("anna"), member("otto", { is_root: !!root })]
    followJoined(tabs.byId["attach:solo"], before, { ...JOINED, creatures, has_root: !!root })
    expect(tabs.tabs.map(({ target }) => target)).toEqual(["team"])
    expect(useChatStore("team").activeTab).toBe(place)
    expect(localStorage.getItem(draftKeyFor("team", place))).toBe(at ? "half a thought" : null)
  })

  it("leaves the reader of the other tab where they are", () => {
    const tabs = open("team")
    useChatStore("solo").openTab("otto")
    localStorage.setItem(draftKeyFor("solo", "anna"), "older")
    localStorage.setItem(draftKeyFor("team", "anna"), "newer")
    followJoined(tabs.byId["attach:solo"], null, JOINED)
    expect(tabs.tabs.map(({ target }) => target)).toEqual(["team"])
    expect(useChatStore("team").activeTab).toBe("anna")
    expect(localStorage.getItem(draftKeyFor("team", "anna"))).toBe("newer")
  })
})
