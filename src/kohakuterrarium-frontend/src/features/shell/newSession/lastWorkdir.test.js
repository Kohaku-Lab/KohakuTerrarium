import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

const settingsAPI = vi.hoisted(() => ({ getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI }))

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { _resetUIPrefsForTests, ensureUIPrefsLoaded } from "@/platform/prefs/uiPrefs"
import { lastWorkdir, rememberWorkdir } from "./lastWorkdir"

beforeEach(() => {
  vi.useRealTimers()
  localStorage.clear()
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  settingsAPI.getUIPrefs.mockReset().mockResolvedValue({ values: {} })
  settingsAPI.updateUIPrefs.mockReset().mockResolvedValue({ values: {} })
})

describe("lastWorkdir", () => {
  it("keeps the latest folder of each machine apart", () => {
    expect(lastWorkdir("_host")).toBe("")
    rememberWorkdir("_host", "/old")
    rememberWorkdir("_host", "/work/app")
    rememberWorkdir("worker-1", "/srv/app")
    expect(lastWorkdir("_host")).toBe("/work/app")
    expect(lastWorkdir("worker-1")).toBe("/srv/app")
    expect(lastWorkdir("worker-2")).toBe("")
    expect(lastWorkdir("")).toBe("")
  })

  it("never offers one backend host's or user's folder to another", () => {
    const hosts = useHostsStore()
    const auth = useAuthStore()
    rememberWorkdir("_host", "/mine")
    hosts.$patch({ activeHostId: "remote" })
    expect(lastWorkdir("_host")).toBe("")
    hosts.$patch({ activeHostId: null })
    auth.$patch({ sameOriginUser: { id: 7, username: "bob" } })
    expect(lastWorkdir("_host")).toBe("")
    auth.$patch({ sameOriginUser: null })
    expect(lastWorkdir("_host")).toBe("/mine")
  })

  it("comes back from the server copy in a browser that has no local one", async () => {
    vi.useFakeTimers()
    rememberWorkdir("_host", "/work/app")
    await vi.advanceTimersByTimeAsync(2000)
    expect(settingsAPI.updateUIPrefs).toHaveBeenCalledTimes(1)
    const [values] = settingsAPI.updateUIPrefs.mock.calls[0]

    localStorage.clear()
    _resetUIPrefsForTests()
    expect(lastWorkdir("_host")).toBe("")
    settingsAPI.getUIPrefs.mockResolvedValue({ values })
    await ensureUIPrefsLoaded()
    expect(lastWorkdir("_host")).toBe("/work/app")
  })

  it("ignores a stored value that is not a map of paths", () => {
    rememberWorkdir("_host", "/work/app")
    const key = localStorage.key(0)
    for (const bad of ['"text"', "[1]", "null", "{", '{"_host":5}']) {
      localStorage.setItem(key, bad)
      _resetUIPrefsForTests()
      expect(lastWorkdir("_host")).toBe("")
    }
    localStorage.setItem(key, '"text"')
    rememberWorkdir("_host", "/again")
    expect(lastWorkdir("_host")).toBe("/again")
  })
})
