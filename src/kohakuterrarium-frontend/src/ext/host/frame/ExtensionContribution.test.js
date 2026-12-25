import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, provide } from "vue"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ default: { post: vi.fn(), get: vi.fn() } }))

import ExtensionContribution from "@/ext/host/frame/ExtensionContribution.vue"
import { closeOwnerSocket, setOwnerSocketFactory } from "@/ext/host/frame/ownerSocket"
import { useOwner } from "@/ext/sdk/index"
import { contributionComponents, extState, runtime } from "@/ext/kinds/state"
import { SCOPE_INJECT_KEY } from "@/platform/scope/useScope"
import { useChatStore } from "@/features/chat/store/chat"
import { useInstancesStore } from "@/state/sessions/instances"
import api from "@/platform/api/api"

const stubs = { "el-button": { template: "<button><slot /></button>" } }

function mountIn(contribution, scope = "graph_1") {
  const Wrapper = defineComponent({
    setup() {
      provide(SCOPE_INJECT_KEY, scope)
      return () => h(ExtensionContribution, { pkg: "alpha", contribution })
    },
  })
  return mount(Wrapper, { global: { stubs } })
}

describe("ExtensionContribution", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    closeOwnerSocket({ forget: true })
    setOwnerSocketFactory(() => ({ send() {}, close() {}, readyState: 0 }))
    contributionComponents.clear()
    extState.packages = [{ package: "alpha", contributes: [], handle: { package: "alpha" } }]
    runtime.ensureLoaded = async () => {}
    useInstancesStore().list = [
      { id: "graph_1", graph_id: "graph_1", creatures: [{ name: "alice" }] },
    ]
  })

  it("says that the focused creature lacks the plugin instead of showing its panel", async () => {
    const err = new Error("404")
    err.response = { status: 404, data: { detail: { error: "owner_not_loaded", message: "no" } } }
    api.post.mockRejectedValue(err)
    contributionComponents.set("ext:alpha/p", { template: "<div class='real'>panel</div>" })
    const wrapper = mountIn({ kind: "panel", id: "p", label: "P", owner: "plugin:counter" })
    await flushPromises()
    expect(wrapper.find("[data-test=ext-owner-absent]").text()).toContain(
      "does not run this plugin",
    )
    expect(wrapper.find(".real").exists()).toBe(false)
    expect(api.post.mock.calls[0][1]).toEqual({
      owner: "plugin:counter",
      session_id: "graph_1",
      creature_id: "alice",
    })
  })

  it("shows a panel again by itself once the machine of its creature is back", async () => {
    const lost = { response: { status: 404, data: { detail: { error: "owner_not_loaded" } } } }
    api.post.mockRejectedValue(lost)
    contributionComponents.set("ext:alpha/p", { template: "<div class='real'>panel</div>" })
    const chat = useChatStore("graph_1")
    chat.activeTab = "alice"
    chat.awayByTab = { alice: "desk" }
    const wrapper = mountIn({ kind: "panel", id: "p", label: "P", owner: "plugin:counter" })
    await flushPromises()
    expect(wrapper.find("[data-test=ext-owner-absent]").text()).toContain("desk")

    api.post.mockResolvedValue({ data: { state: {} } })
    chat.awayByTab = {}
    await flushPromises()
    expect(wrapper.find(".real").exists()).toBe(true)
  })

  it("says above a page that it was made for another version, and leaves the page there", async () => {
    contributionComponents.set("ext:alpha/s", { template: "<div class='real'>page</div>" })
    const about = { package: "alpha", version: "0.3.2", contributes: [], handle: {} }
    const page = { kind: "settings", id: "s", label: "S", owner: "package:alpha" }
    for (const fits of [true, false]) {
      extState.packages = [{ ...about, fits }]
      const wrapper = mountIn(page)
      await flushPromises()
      expect(wrapper.find(".real").exists()).toBe(true)
      expect(wrapper.find("[data-test=ext-made-for-other]").exists()).toBe(!fits)
    }
  })

  it("shows the panel with owner state once the plugin is loaded", async () => {
    api.post.mockResolvedValue({ data: { state: { turns: 4 } } })
    contributionComponents.set(
      "ext:alpha/p",
      defineComponent({
        setup() {
          const owner = useOwner()
          return () => h("div", { class: "real" }, `turns ${owner.state.value?.turns}`)
        },
      }),
    )
    const wrapper = mountIn({ kind: "panel", id: "p", label: "P", owner: "plugin:counter" })
    await flushPromises()
    expect(wrapper.find(".real").text()).toBe("turns 4")
    expect(wrapper.find(".kt-ext-contribution").classes()).toContain("kt-v2")
  })

  it("draws a frame contribution in a sandboxed iframe without loading the entry", async () => {
    const ensure = vi.fn()
    runtime.ensureLoaded = ensure
    runtime.loadFrameDocument = vi.fn(async () => "<!doctype html><html><body>hi</body></html>")
    const wrapper = mountIn({
      kind: "tab",
      id: "f",
      label: "Framed",
      owner: "package:alpha",
      isolation: "frame",
    })
    await vi.waitFor(() => expect(wrapper.find("[data-test=ext-frame]").exists()).toBe(true))
    const frame = wrapper.find("[data-test=ext-frame]")
    expect(frame.attributes("sandbox")).toBe("allow-scripts")
    expect(frame.attributes("srcdoc")).toContain("hi")
    expect(runtime.loadFrameDocument).toHaveBeenCalledWith("alpha")
    expect(ensure).not.toHaveBeenCalled()
  })

  it("contains a crashing component and a failed load", async () => {
    contributionComponents.set("ext:alpha/s", {
      setup() {
        throw new Error("render exploded")
      },
    })
    const wrapper = mountIn({ kind: "settings", id: "s", label: "S", owner: "package:alpha" })
    await flushPromises()
    expect(wrapper.find("[data-test=ext-error]").text()).toContain("render exploded")

    runtime.ensureLoaded = async () => {
      throw new Error("entry 404")
    }
    const failed = mountIn({ kind: "settings", id: "other", label: "O", owner: "package:alpha" })
    await flushPromises()
    expect(failed.find("[data-test=ext-error]").text()).toContain("entry 404")
    expect(api.post).not.toHaveBeenCalled()
  })
})
