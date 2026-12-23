import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: {
    session: vi.fn(),
    list: vi.fn(),
    version: vi.fn(),
    blob: vi.fn(),
    image: vi.fn(),
    restore: vi.fn(),
  },
}))
vi.mock("@/platform/device/useDensity", () => ({
  useDensity: () => ({ isCompact: { value: true } }),
}))

import { ref } from "vue"

import PearlList from "./PearlList.vue"
import PearlPage from "./PearlPage.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

const ChatComposerBar = {
  props: ["composer"],
  template: "<button data-test='send' @click='composer.send()'>send</button>",
}
const AppFrame = {
  props: ["html"],
  emits: ["pointed"],
  template: "<div data-test='frame'>{{ html }}</div>",
}
const CodeFileView = { props: ["text"], template: "<pre data-test='code'>{{ text }}</pre>" }
const version = (number) => ({
  version_id: `v${number}`,
  ids: [`v${number}`],
  number,
  title: "Plan",
  media_type: "text/html",
  made_by: "creature",
  made_at: 100 + number,
  change: { kind: number === 1 ? "made" : "edited", edits: 1 },
})
const PEARL = {
  pearl_id: "w1",
  kind: "page",
  title: "Plan",
  versions: [version(1), version(2)],
}

const height = window.innerHeight
let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  pearlsAPI.version.mockImplementation(async (_scope, _pearl, id) => ({
    title: "Plan",
    html: `<p>${id}</p>`,
    data: null,
    allowed_hosts: [],
    state: {},
  }))
})
afterEach(() => {
  wrapper?.unmount()
  window.innerHeight = height
})

async function open(component, pearls) {
  pearlsAPI.session.mockResolvedValue({})
  pearlsAPI.list.mockImplementation(async ({ creature }) => ({
    recorded: true,
    pearls: creature === "lead" ? pearls : [],
  }))
  const host = mountInSession(component, {
    stubs: { AppFrame, ChatComposerBar, CodeFileView, teleport: true },
  })
  wrapper = host.wrapper
  await flushPromises()
  return host
}
const at = (name) => wrapper.find(`[data-test='${name}']`)
const click = async (name) => {
  await at(name).trigger("click")
  await flushPromises()
}

describe("PearlPage", () => {
  it("shows the pearl, its versions and its source, each list as a sheet", async () => {
    await open(PearlPage, [PEARL])
    expect(at("canvas-title").text()).toContain("Plan")
    expect(at("canvas-title").text()).toContain("Page · Version 2")
    expect(at("frame").text()).toBe("<p>v2</p>")

    await click("canvas-versions")
    expect(at("canvas-sheet").exists()).toBe(true)
    await wrapper.findAll("[data-test='canvas-version']")[1].trigger("click")
    await flushPromises()
    expect(at("canvas-sheet").exists()).toBe(false)
    expect(at("pearl-notice").exists()).toBe(true)
    expect(at("frame").text()).toBe("<p>v1</p>")

    await click("canvas-source")
    expect(at("code").text()).toBe("<p>v1</p>")
    await click("canvas-more")
    expect(at("canvas-sheet").find("[data-test='canvas-versions']").exists()).toBe(false)
  })

  it("has no footer when the phone lies flat, and keeps its steps under More", async () => {
    window.innerHeight = 360
    await open(PearlPage, [PEARL])
    expect(at("canvas-versions").exists()).toBe(false)
    await click("canvas-more")
    await click("canvas-versions")
    expect(wrapper.findAll("[data-test='canvas-version']")).toHaveLength(2)
    await click("sheet-close")
    await click("canvas-more")
    await click("canvas-source")
    expect(at("canvas-sheet").exists()).toBe(false)
    expect(at("code").exists()).toBe(true)
  })

  it("shows the composer once the user pointed, and goes back to the chat when it is sent", async () => {
    const { ctx, chat } = await open(PearlPage, [PEARL])
    chat.activeTab = "worker"
    ctx.openSide("canvas")
    const send = vi.fn(async () => {})
    const { attachments } = ctx.column
    ctx.column.actions.value = { composer: { attachments, composerEl: ref(null), send } }

    await click("canvas-point")
    wrapper.findComponent(AppFrame).vm.$emit("pointed", { element: "p", text: "Hi", label: "Hi" })
    await flushPromises()
    expect(chat.activeTab).toBe("root")
    expect(at("canvas-composer").exists()).toBe(true)
    expect(at("canvas-versions").exists()).toBe(false)

    await click("send")
    expect(send).toHaveBeenCalledTimes(1)
    expect(ctx.side.value).toBeTruthy()

    send.mockImplementation(async () => (attachments.value = []))
    await click("send")
    expect(ctx.side.value).toBeFalsy()
    expect(at("canvas-composer").exists()).toBe(false)
  })

  it("says that there is nothing yet", async () => {
    await open(PearlPage, [])
    expect(at("canvas-empty").exists()).toBe(true)
    expect(at("canvas-more").exists()).toBe(false)
  })
})

describe("PearlList", () => {
  it("opens the chosen pearl on its page", async () => {
    const { ctx } = await open(PearlList, [PEARL, { ...PEARL, pearl_id: "w2", title: "Map" }])
    const rows = wrapper.findAll("[data-test='canvas-entry']")
    expect(rows).toHaveLength(2)
    await rows.find((row) => row.text().includes("Map")).trigger("click")
    expect(ctx.side.value.kind).toBe("canvas")
  })
})
