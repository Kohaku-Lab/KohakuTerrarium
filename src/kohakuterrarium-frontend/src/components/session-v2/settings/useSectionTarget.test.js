import { describe, expect, it } from "vitest"
import { nextTick, reactive, ref } from "vue"

import { useSectionTarget } from "./useSectionTarget"

function fakeSession(names, activeTab) {
  return {
    instance: ref({ creatures: names.map((name) => ({ name })) }),
    chat: reactive({ activeTab, _rootSourceName: null }),
  }
}

describe("useSectionTarget", () => {
  it("starts on the creature whose conversation is open in chat", () => {
    const session = fakeSession(["alpha", "beta"], "beta")
    expect(useSectionTarget(session).value).toBe("beta")
  })

  it("follows the chat when another creature's conversation is opened", async () => {
    const session = fakeSession(["alpha", "beta"], "alpha")
    const target = useSectionTarget(session)
    session.chat.activeTab = "beta"
    await nextTick()
    expect(target.value).toBe("beta")
  })

  it("keeps the user's pick while the chat stays on the same creature", async () => {
    const session = fakeSession(["alpha", "beta", "gamma"], "alpha")
    const target = useSectionTarget(session)
    target.value = "gamma"
    session.chat.activeTab = "ch:room"
    await nextTick()
    expect(target.value).toBe("gamma")
    session.chat.activeTab = "beta"
    await nextTick()
    expect(target.value).toBe("beta")
  })

  it("stays put when a channel is opened in chat", async () => {
    const session = fakeSession(["alpha", "beta"], "beta")
    const target = useSectionTarget(session)
    session.chat.activeTab = "ch:room"
    await nextTick()
    expect(target.value).toBe("beta")
  })

  it("falls back when the targeted creature leaves the session", async () => {
    const session = fakeSession(["alpha", "beta"], "alpha")
    const target = useSectionTarget(session)
    target.value = "beta"
    session.instance.value = { creatures: [{ name: "alpha" }] }
    await nextTick()
    expect(target.value).toBe("alpha")
  })
})
