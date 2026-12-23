import { afterEach, expect, it } from "vitest"

import { invitationLink, takeInvitation } from "@/features/accounts/auth/invitation"

afterEach(() => window.history.replaceState(null, "", "/"))

it("reads the invitation of a link once and takes it out of the address", () => {
  const link = new URL(invitationLink("http://kt.lan:8001/", "a+b/c=&d"))
  expect(link.origin + link.pathname + link.search).toBe("http://kt.lan:8001/")
  window.history.replaceState(null, "", `/?view=x${link.hash}`)
  expect(takeInvitation()).toBe("a+b/c=&d")
  expect(window.location.href).toMatch(/\/\?view=x$/)
  expect(takeInvitation()).toBe("")
})

it("leaves every other address alone", () => {
  window.history.replaceState(null, "", "/#section")
  expect(takeInvitation()).toBe("")
  expect(window.location.hash).toBe("#section")
  window.history.replaceState(null, "", "/#invite=%E0%A4%A")
  expect(takeInvitation()).toBe("")
})
