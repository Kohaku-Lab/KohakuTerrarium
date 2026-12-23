import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn().mockResolvedValue({ values: {} }) },
}))

import { eachModelOnce, recentModels, rememberModels } from "./recentModels"
import { useAuthStore } from "@/platform/hosts/auth"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

beforeEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
})

describe("models used lately", () => {
  it("keeps the newest first, each model once with its last variations, six at most", () => {
    rememberModels(["a/one", "b/one"])
    rememberModels(["c/two@speed=fast", "a/one@reasoning=high", ""])
    expect(recentModels()).toEqual(["c/two@speed=fast", "a/one@reasoning=high", "b/one"])
    rememberModels([1, 2, 3, 4, 5].map((n) => `p/m${n}`))
    expect(recentModels()).toHaveLength(6)
    expect(recentModels()[5]).toBe("c/two@speed=fast")
  })

  it("drops what is no selector", () => {
    expect(eachModelOnce([null, "", "@x=1", "bare", "bare@x=1"])).toEqual(["bare"])
  })

  it("is kept for each user", () => {
    rememberModels(["a/one"])
    useAuthStore().sameOriginUser = { id: 7 }
    expect(recentModels()).toEqual([])
  })
})
