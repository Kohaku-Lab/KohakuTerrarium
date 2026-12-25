/**
 * Takes the tabs along whose session goes on as another one, also those nobody looks at.
 * Each time the running sessions were read, the open tabs without one of them are looked
 * up, one after the other: a server that is starting answers late, and the page has few
 * connections. One that is not found is looked up again once other sessions run.
 */

import { useInstancesStore } from "@/features/shell/store/instances"
import { matchesInstance } from "@/features/shell/store/matchesInstance"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

const SURFACES = new Set(["attach", "inspector"])

/** Follow joined sessions from now on; returns what ends it. */
export function followJoinedTabs() {
  const instances = useInstancesStore()
  const tabs = useTabsStore()
  // The session of each tab as it was last seen, and among which sessions one was missed.
  const seen = new Map()
  const missed = new Map()
  // The tabs of whose session only the list was known; each is read once, one after the other.
  const asked = new Set()
  let learning = Promise.resolve()
  // The tabs to look up, and whether that is under way.
  const wanted = new Set()
  let looking = false

  const running = () =>
    instances.list
      .map(({ id, creature_count: count }) => `${id}:${count}`)
      .sort()
      .join()
  const listed = (target) => instances.list.find((one) => matchesInstance(one, target))

  async function learn(target) {
    if (seen.get(target)?.creatures.length !== 0) return
    const read = await instances.peek(target).catch(() => null)
    if (read && seen.has(target) && matchesInstance(read, target)) seen.set(target, read)
  }

  async function lookUpWanted() {
    if (looking) return
    looking = true
    try {
      for (const target of wanted) {
        wanted.delete(target)
        if (!listed(target)) await lookUp(target)
      }
    } finally {
      looking = false
    }
  }

  async function lookUp(target) {
    const scope = getRuntimeScope()
    missed.set(target, running())
    let loaded
    try {
      loaded = await instances.peek(target)
    } catch (err) {
      if (err?.response?.status !== 404) missed.delete(target)
      return
    }
    const { chat, inspector } = tabs.surfaceTabsForTarget(target)
    const tab = chat || inspector
    if (!tab || scope !== getRuntimeScope() || matchesInstance(loaded, target)) return
    const { followJoined } = await import("@/features/shell/tabs/kinds/followJoined")
    if (tabs.isOpen(tab.id)) followJoined(tab, seen.get(target), loaded)
  }

  function look() {
    const open = tabs.tabs.filter(({ kind, target }) => target && SURFACES.has(kind))
    const targets = new Set(open.map(({ target }) => target))
    for (const known of [seen, missed, asked, wanted])
      for (const target of known.keys()) if (!targets.has(target)) known.delete(target)
    const now = running()
    for (const target of targets) {
      const instance = listed(target)
      if (instance) {
        if (instance.creatures.length || !seen.has(target)) seen.set(target, instance)
        missed.delete(target)
        if (!asked.has(target)) learning = learning.then(() => learn(target))
        asked.add(target)
      } else if (missed.get(target) !== now) wanted.add(target)
    }
    void lookUpWanted()
  }

  return instances.$onAction(({ name, after }) => {
    if (name === "fetchAll") after((read) => read && look())
  })
}
