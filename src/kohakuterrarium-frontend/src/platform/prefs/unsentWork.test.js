import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { unsentKeyFor } from "@/features/chat/store/sending/unanswered"
import { draftKeyFor } from "@/features/chat/composer/drafts"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { stubServers } from "@/platform/hosts/testing/fakeServers"
import { forgottenElsewhere, hasUnsentWork } from "@/platform/prefs/unsentWork"

const TYPED = [
  draftKeyFor("s1", "alice"),
  unsentKeyFor("s1"),
  "kt.newSession.draft",
  "kt.v2.canvas.drafts.s1",
  "kt.v2.files.drafts.s1",
  "studio:draft:creature:/p:bob",
  "studio:draft:module:/p:tools:water",
]

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  stubServers({ "": { accounts: "required" }, "http://far": { accounts: "required" } })
  for (const key of TYPED) localStorage.setItem(key, "a secret plan")
  localStorage.setItem("kt.theme", "dark")
})

it("a logout leaves nothing that was typed, also what a view still writes when the page goes", async () => {
  await useAuthStore().logout()
  expect(TYPED.filter((key) => localStorage.getItem(key))).toEqual([])
  expect(localStorage.getItem("kt.theme")).toBe("dark")
  localStorage.setItem(TYPED[0], "a secret plan")
  window.dispatchEvent(new Event("pagehide"))
  expect(hasUnsentWork()).toBe(false)
})

describe("another page of the browser", () => {
  const leave = () => window.dispatchEvent(new Event("pagehide"))
  /** What this page hears when another one forgot it, `ago` milliseconds later. */
  const heard = (host, ago = 0) =>
    forgottenElsewhere(
      { key: "kt.unsent.forgotten", newValue: JSON.stringify({ host, at: Date.now() - ago }) },
      null,
    )

  it("keeps nothing that it still writes", () => {
    expect(heard("")).toBe(true)
    expect(hasUnsentWork()).toBe(false)
    localStorage.setItem(TYPED[0], "a secret plan")
    leave()
    expect(hasUnsentWork()).toBe(false)
  })

  it("that wakes up late leaves what somebody else has typed since", () => {
    TYPED.slice(1).forEach((key) => localStorage.removeItem(key))
    localStorage.setItem(TYPED[0], "a poem of Jo")
    expect(heard("", 3600_000)).toBe(true)
    localStorage.setItem(TYPED[0], "a secret plan")
    localStorage.setItem(TYPED[1], "a secret plan")
    leave()
    expect(localStorage.getItem(TYPED[0])).toBe("a poem of Jo")
    expect(localStorage.getItem(TYPED[1])).toBe(null)
  })

  it("that shows another server keeps its own", () => {
    expect(heard("far")).toBe(false)
    expect(TYPED.filter((key) => !localStorage.getItem(key))).toEqual([])
  })
})

it("a logout of another server leaves what was typed for this one", async () => {
  const hosts = useHostsStore()
  const id = hosts.addHost({ name: "Far", url: "http://far" })
  await useAuthStore().logout(hosts.hosts.find((host) => host.id === id))
  expect(TYPED.filter((key) => !localStorage.getItem(key))).toEqual([])
})
