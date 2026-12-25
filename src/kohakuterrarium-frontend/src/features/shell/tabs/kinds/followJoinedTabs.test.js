import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest"

import { draftKeyFor } from "@/features/session/chat/drafts"
import { useInstancesStore } from "@/features/shell/store/instances"
import { followJoinedTabs } from "@/features/shell/tabs/kinds/followJoinedTabs"
import { registerTabKind } from "@/features/shell/tabs/store/tabKindRegistry"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"

const listed = (id, count = 1) => ({ session_id: id, creatures: count })
const TEAM = {
  session_id: "s-team",
  config_name: "team",
  creatures: [
    { name: "anna", creature_id: "id-anna" },
    { name: "otto", creature_id: "id-otto" },
  ],
}
const gone = Object.assign(new Error("not found"), { response: { status: 404 } })

let stop
let tabs
let running
let leadsTo

/** Read the running sessions as the shell does when it hears that they changed. */
async function read(...sessions) {
  running = sessions
  await useInstancesStore().fetchAll()
}
const targets = () => tabs.tabs.map(({ target }) => target)

// It is loaded when first needed.
beforeAll(() => import("@/features/shell/tabs/kinds/followJoined"), 30_000)

beforeEach(async () => {
  localStorage.clear()
  setActivePinia(createPinia())
  leadsTo = {}
  vi.spyOn(sessionAPI, "listActive").mockImplementation(async () => running)
  vi.spyOn(sessionAPI, "getActive").mockImplementation(async (id) => {
    if (leadsTo[id] instanceof Error || !leadsTo[id]) throw leadsTo[id] || gone
    return leadsTo[id]
  })
  registerTabKind({ kind: "attach", component: { template: "<div />" } })
  registerTabKind({ kind: "inspector", component: { template: "<div />" } })
  tabs = useTabsStore()
  stop = followJoinedTabs()
  leadsTo["s-otto"] = { ...listed("s-otto"), name: "A trip", creatures: [TEAM.creatures[1]] }
  tabs.openTab({ kind: "attach", id: "attach:s-otto", target: "s-otto" })
  tabs.openTab({ kind: "inspector", id: "inspect:s-otto", target: "s-otto" })
  tabs.openTab({ kind: "attach", id: "attach:s-other", target: "s-other" })
  localStorage.setItem(draftKeyFor("s-otto", "otto"), "half a thought")
  await read(listed("s-otto"), listed("s-other"), listed("s-team"))
  await vi.waitFor(() => expect(sessionAPI.getActive).toHaveBeenCalledTimes(2))
  await read(listed("s-otto"), listed("s-other"), listed("s-team"))
  leadsTo = {}
  sessionAPI.getActive.mockClear()
})

afterEach(() => {
  stop()
  vi.restoreAllMocks()
})

it("takes the tabs in the background along when their session was joined", async () => {
  leadsTo["s-otto"] = TEAM
  await read(listed("s-other"), listed("s-team", 2))
  await vi.waitFor(() => expect(targets()).toEqual(["s-team", "s-team", "s-other"]))
  expect(tabs.activeTab.target).toBe("s-other")
  expect(tabs.surfaceTabsForTarget("s-team")).toMatchObject({
    chat: { initialTab: "otto" },
    inspector: { target: "s-team" },
  })
  expect(localStorage.getItem(draftKeyFor("s-team", "otto"))).toBe("half a thought")
})

it("leaves the tab of a stopped session, and looks again only when other sessions run", async () => {
  await read(listed("s-other"), listed("s-team"))
  await vi.waitFor(() => expect(sessionAPI.getActive).toHaveBeenCalledTimes(1))
  await read(listed("s-other"), listed("s-team"))
  expect(sessionAPI.getActive).toHaveBeenCalledTimes(1)
  expect(targets()).toEqual(["s-otto", "s-otto", "s-other"])

  leadsTo["s-otto"] = TEAM
  await read(listed("s-other"), listed("s-team", 2))
  await vi.waitFor(() => expect(targets()).toEqual(["s-team", "s-team", "s-other"]))
})

it("asks again after an answer that did not come", async () => {
  leadsTo["s-otto"] = new Error("no connection")
  await read(listed("s-other"), listed("s-team", 2))
  leadsTo["s-otto"] = TEAM
  await read(listed("s-other"), listed("s-team", 2))
  await vi.waitFor(() => expect(targets()).toEqual(["s-team", "s-team", "s-other"]))
})

it("leaves the page its connections while many tabs wait for a server that starts", async () => {
  for (const id of ["a", "b", "c"]) tabs.openTab({ kind: "attach", id: `attach:${id}`, target: id })
  let answer
  let unanswered = 0
  const targetsAsked = []
  sessionAPI.getActive.mockImplementation((id) => {
    targetsAsked.push(id)
    unanswered++
    return new Promise((_resolve, reject) => {
      answer = () => {
        unanswered--
        reject(gone)
      }
    })
  })
  await read(listed("s-otto"), listed("s-other"))
  for (const id of ["a", "b", "c"]) {
    await vi.waitFor(() => expect(targetsAsked.at(-1)).toBe(id))
    expect(unanswered).toBe(1)
    answer()
  }
})
