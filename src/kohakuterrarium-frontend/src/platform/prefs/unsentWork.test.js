import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import { unsentKeyFor } from "@/features/chat/store/unanswered"
import { draftKeyFor } from "@/features/session/chat/drafts"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { stubServers } from "@/platform/hosts/testing/fakeServers"
import { hasUnsentWork } from "@/platform/prefs/unsentWork"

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

it("a logout of another server leaves what was typed for this one", async () => {
  const hosts = useHostsStore()
  const id = hosts.addHost({ name: "Far", url: "http://far" })
  await useAuthStore().logout(hosts.hosts.find((host) => host.id === id))
  expect(TYPED.filter((key) => !localStorage.getItem(key))).toEqual([])
})
