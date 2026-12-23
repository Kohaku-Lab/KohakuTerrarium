import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ default: { get: vi.fn() } }))

import { useAccess } from "@/platform/hosts/useAccess"
import { useAccessStore } from "@/platform/hosts/access"
import { useAuthStore } from "@/platform/hosts/auth"
import { _resetHostsStorageForTests, useHostsStore } from "@/platform/hosts/hosts"
import api from "@/platform/api/api"

const LIMITED = { limited: true, folders: [] }

function accounts(role, mode = "required") {
  const auth = useAuthStore()
  auth.capabilitiesByHost = { _same_origin: { multi_user: { enabled: mode !== "off", mode } } }
  auth.sameOriginUser = role ? { id: role === "admin" ? 1 : 2, role } : null
}

const closed = () =>
  ["logs", "env", "terminal", "model"].filter((part) => !useAccessStore().isOpen(part))

beforeEach(() => {
  localStorage.clear()
  _resetHostsStorageForTests()
  setActivePinia(createPinia())
  api.get.mockReset()
})

describe("access", () => {
  it.each([
    [null, "off"],
    [null, "optional"],
    ["admin", "required"],
  ])("asks nothing for %s with accounts %s, and keeps nothing back", async (role, mode) => {
    accounts(role, mode)
    await useAccessStore().load()
    expect(closed()).toEqual([])
    expect(api.get).not.toHaveBeenCalled()
  })

  it("leaves out what a limited account cannot use, and nothing for a trusted one", async () => {
    accounts("user")
    api.get.mockResolvedValue({ data: LIMITED })
    await useAccessStore().load()
    expect(closed()).toEqual(["logs", "env", "terminal"])
    api.get.mockResolvedValue({ data: { limited: false, folders: [] } })
    await useAccessStore().load()
    expect(closed()).toEqual([])
  })

  it("keeps nothing back on a host of an earlier version", async () => {
    accounts("user")
    api.get.mockRejectedValue({ response: { status: 404 } })
    await useAccessStore().load()
    expect(closed()).toEqual([])
  })

  it("drops a late answer to the account before", async () => {
    accounts(null)
    mount({ setup: () => (useAccess(), () => null) })
    let answerFirst
    api.get.mockReturnValueOnce(new Promise((resolve) => (answerFirst = resolve)))
    accounts("user")
    await flushPromises()
    accounts("admin")
    await flushPromises()
    answerFirst({ data: LIMITED })
    await flushPromises()
    expect(api.get).toHaveBeenCalledTimes(1)
    expect(closed()).toEqual([])
  })

  it("asks the host the page is at now", async () => {
    const hosts = useHostsStore()
    accounts("user")
    api.get.mockResolvedValue({ data: LIMITED })
    mount({ setup: () => (useAccess(), () => null) })
    await flushPromises()
    expect(closed()).not.toEqual([])
    const id = hosts.addHost({ name: "X", url: "http://kt" })
    useAuthStore().capabilitiesByHost = {
      [id]: { multi_user: { enabled: false, mode: "off" } },
    }
    hosts.setActive(id)
    await flushPromises()
    expect(closed()).toEqual([])
  })
})
