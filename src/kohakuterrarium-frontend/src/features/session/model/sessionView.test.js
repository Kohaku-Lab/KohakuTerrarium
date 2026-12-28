import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { computed, ref } from "vue"

const kept = vi.hoisted(() => new Map())
vi.mock("@/platform/prefs/uiPrefs", async (importOriginal) => ({
  ...(await importOriginal()),
  readLocalPref: (key) => kept.get(key) ?? null,
  writeLocalPref: (key, value) => kept.set(key, value),
}))

import { createSessionV2 } from "./sessionContext"
import { useSessionView } from "./sessionView"
import { resetViews, settingsOf } from "@/features/chat/widgets/view/views"
import { useTabsStore } from "@/state/tabs/tabs"

let wrapper

/** The page of session `s1`, `px` wide. */
function open({ phone = false, px = 1400 } = {}) {
  useTabsStore().openSurface("s1", "chat")
  let ctx, view
  wrapper = mount({
    setup() {
      ctx = createSessionV2({
        instance: computed(() => ({ id: "s1", graph_id: "s1", creatures: [{ name: "moss" }] })),
        instanceId: ref("s1"),
        chat: { $id: "chat:s1" },
        phone: ref(phone),
      })
      view = useSessionView(ctx, { width: () => px })
      return () => null
    },
  })
  const settings = () => settingsOf("s1")
  return { ctx, view, settings, now: (name) => settings()[name].now }
}

beforeEach(() => {
  kept.clear()
  setActivePinia(createPinia())
})
afterEach(() => {
  wrapper?.unmount()
  resetViews()
})

describe("the session page as a creature may change it", () => {
  it("shows every value it offers, and all of it goes back", async () => {
    const { ctx, view, settings, now } = open()
    ctx.setTab("status")
    const before = view.mark()
    for (const name of Object.keys(settings())) {
      for (const value of settings()[name].values) {
        const back = view.keep()
        settings()[name].set(value)
        expect(now(name), `${name} ${value}`).toBe(value)
        await back()
        expect(view.mark(), `${name} ${value}`).toBe(before)
      }
    }
  })

  it("goes back in the page that took its place when the window was divided", async () => {
    const first = open()
    first.settings().beside_chat.set("graph")
    const before = first.view.mark()
    const back = first.view.keep()
    first.settings().record.set("trace")
    wrapper.unmount()
    const second = open()
    expect([second.now("record"), second.now("beside_chat")]).toEqual(["trace", "none"])
    await back()
    expect(second.view.mark()).toBe(before)
    expect(second.now("beside_chat")).toBe("graph")
  })

  it("is not remembered as what the person opened", () => {
    const { ctx, settings } = open()
    ctx.setTab("status")
    const before = [...kept]
    settings().tab.set("workspace")
    settings().beside_chat.set("graph")
    expect(ctx.tab.value).toBe("chat")
    expect([...kept]).toEqual(before)
  })

  it("offers nothing that starts something, and no record without the room for it", () => {
    const { settings } = open({ px: 700 })
    expect(settings().beside_chat.values).not.toContain("terminal")
    // Nobody works at a screen here.
    expect(settings().beside_chat.values).not.toContain("screen")
    expect(settings().panel.values).toContain("memory")
    expect(Object.keys(settings())).not.toContain("record")
  })

  it("on a phone offers what a phone has", () => {
    const { settings, now } = open({ phone: true, px: 390 })
    expect(Object.keys(settings())).toEqual(["tab", "panel"])
    expect(settings().tab.values).not.toContain("workspace")
    settings().panel.set("usage")
    expect(now("panel")).toBe("usage")
    settings().panel.set("none")
    expect(now("panel")).toBe("none")
  })
})
