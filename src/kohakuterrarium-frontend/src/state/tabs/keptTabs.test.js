/** The open tabs, kept for each window and each server. */

import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const KEY = "kt.tabs.state"
const tabs = (...ids) => ({ tabs: ids.map((id) => ({ id })) })
const ids = (kept) => kept?.tabs.map((tab) => tab.id)
let kept

beforeEach(async () => {
  localStorage.clear()
  sessionStorage.clear()
  setActivePinia(createPinia())
  vi.resetModules()
  kept = await import("./keptTabs")
})

it("gives each window its own tabs back, and a new window those changed last", () => {
  kept.keepTabs(tabs("mine"))
  // Another window writes to the place both of them share.
  localStorage.setItem(KEY, JSON.stringify({ ...tabs("other"), server: "" }))
  expect(ids(kept.readKeptTabs())).toEqual(["mine"])
  sessionStorage.clear()
  expect(ids(kept.readKeptTabs())).toEqual(["other"])
})

it("takes the tabs of 2.2.7 along for the server in use, and no newer ones of another", () => {
  const hosts = { schema: 2, activeHostId: "far", page: {} }
  hosts.hosts = [{ id: "far", name: "Far", url: "http://far" }]
  localStorage.setItem("kt.hosts.v1", JSON.stringify(hosts))
  localStorage.setItem(KEY, JSON.stringify(tabs("old")))
  setActivePinia(undefined)
  expect(ids(kept.readKeptTabs())).toEqual(["old"])
  localStorage.setItem(KEY, JSON.stringify({ ...tabs("home"), server: "" }))
  expect(kept.readKeptTabs()).toBeNull()
})

it("keeps nothing of the old server or account once the page goes over to another", () => {
  kept.keepTabs(tabs("mine"))
  kept.forgetTabs()
  kept.keepTabs(tabs("mine"))
  expect(kept.readKeptTabs()).toBeNull()
})
