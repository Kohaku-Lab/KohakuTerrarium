import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import ShortcutHelp from "@/features/shell/commands/ShortcutHelp.vue"
import "@/features/shell/commands/ShortcutWindow.vue"
import "@/design/dialog/elementDialog"
import { ElementDialog } from "@/design/dialog/laterDialogs"
import { phoneChat, PHONE_INSTANCE } from "@/features/session/testing/phoneHost"
import { createSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionCommands } from "@/features/session/model/useSessionCommands"
import { clearDockPanels, registerDockPanel } from "@/ext/kinds/panels/dockPanels"
import { useAccessStore } from "@/platform/hosts/access"
import { usePaletteStore } from "@/state/palette/palette"
import { loadView } from "@/platform/pageVersion/lazyView"

const mounted = []

function shell({ id = "g1", focused = true, phone = false, more = {} } = {}) {
  const ctx = createSessionV2({
    instance: ref({ ...PHONE_INSTANCE, id }),
    instanceId: ref(id),
    chat: phoneChat(),
    focused: ref(focused),
    phone: ref(phone),
  })
  const wrapper = mount({
    setup: () => (useSessionCommands(ctx, { phone: ref(phone), ...more }), () => null),
  })
  mounted.push(wrapper)
  return { ctx, wrapper }
}

function press(key, { target = document.body, ...init } = {}) {
  const event = new KeyboardEvent("keydown", {
    key,
    ctrlKey: true,
    bubbles: true,
    cancelable: true,
    ...init,
  })
  target.dispatchEvent(event)
  return event.defaultPrevented
}

const labels = () => usePaletteStore().commands.map((c) => c.label)

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  clearDockPanels()
})
afterEach(() => {
  mounted.splice(0).forEach((w) => w.unmount())
  document.body.innerHTML = ""
})

describe("session commands", () => {
  it("goes to the session tabs in their order with Ctrl and a digit, also while typing", () => {
    const { ctx } = shell()
    const draft = document.createElement("textarea")
    document.body.append(draft)
    expect(press("3", { target: draft })).toBe(true)
    expect(ctx.tab.value).toBe("status")
    press("6")
    expect(ctx.tab.value).toBe("settings")

    expect(press("7")).toBe(false)
    expect(press("1", { altKey: true })).toBe(false)
    expect(press("1", { shiftKey: true })).toBe(false)
    const terminal = document.createElement("div")
    terminal.className = "xterm"
    terminal.append(document.createElement("textarea"))
    document.body.append(terminal)
    expect(press("1", { target: terminal.firstChild })).toBe(false)
    expect(ctx.tab.value).toBe("settings")
  })

  it("opens tools, extension panels and the server logs from the palette", async () => {
    registerDockPanel({ key: "ext:alpha/budget", label: "Budget", icon: "i-x", component: {} })
    const { ctx } = shell()
    const palette = usePaletteStore()
    const run = (label) => palette.commands.find((c) => c.label === label).handler()
    ctx.setTab("graph")
    run("Open Drives")
    expect([ctx.tab.value, ctx.widget.value]).toEqual(["chat", "drives"])
    run("Open Drives")
    expect(ctx.widget.value).toBe("drives")
    run("Open Budget")
    expect(ctx.widget.value).toBe("ext:alpha/budget")
    run("Open Terminal")
    expect(ctx.side.value.kind).toBe("terminal")
    run("Open the server logs")
    expect([ctx.tab.value, ctx.debugView.value]).toEqual(["debug", "logs"])
  })

  it("leaves out what a limited account cannot use", async () => {
    shell()
    const everything = labels()
    useAccessStore().limited = true
    await nextTick()
    const left = labels()
    expect(everything.filter((label) => !left.includes(label))).toEqual([
      "Open Terminal",
      "Open Screen",
      "Open the server logs",
    ])
  })

  it("belongs to the session that takes the keyboard, and goes with it", async () => {
    const left = shell({ id: "g1" })
    const right = shell({ id: "g2", focused: false })
    const alone = labels().length
    press("2")
    expect([left.ctx.tab.value, right.ctx.tab.value]).toEqual(["graph", "chat"])

    right.ctx.focused.value = true
    left.ctx.focused.value = false
    await nextTick()
    expect(labels()).toHaveLength(alone)
    press("3")
    expect([left.ctx.tab.value, right.ctx.tab.value]).toEqual(["graph", "status"])

    right.wrapper.unmount()
    expect(labels()).toEqual([])
    expect(press("1")).toBe(false)
  })

  it("offers a phone its tabs and the invitation, without keys", () => {
    shell({ phone: true })
    expect(labels()).toHaveLength(6)
    expect(labels()).not.toContain("Go to Workspace")
    expect(usePaletteStore().commands.some((c) => c.shortcut)).toBe(false)
  })

  it("offers a tablet's layout its pages and the tools, with keys only for a real keyboard", () => {
    const { wrapper } = shell({ more: { touch: ref(true) } })
    expect(labels()).not.toContain("Go to Workspace")
    expect(labels()).toContain("Open Terminal")
    expect(usePaletteStore().commands.some((c) => c.shortcut)).toBe(true)
    wrapper.unmount()
    shell({ more: { touch: ref(true), keys: () => false } })
    expect(usePaletteStore().commands.some((c) => c.shortcut)).toBe(false)
  })

  it("is what the shortcut help lists, only while a session is shown", async () => {
    await loadView(ElementDialog)
    const help = mount(ShortcutHelp, {
      global: { stubs: { "el-dialog": { template: "<div><slot /></div>" } } },
    })
    mounted.push(help)
    press("?", { ctrlKey: false })
    await vi.waitFor(() => expect(help.text()).not.toBe(""))
    expect(help.text()).toContain("Search and commands")
    expect(help.text()).not.toContain("This session")
    expect(help.text()).not.toMatch(/preset|layout/i)
    const { wrapper } = shell()
    await nextTick()
    expect(help.text()).toContain("This session")
    expect(help.text()).toMatch(/Go to Graph\s*Ctrl\s*2/)
    wrapper.unmount()
    await nextTick()
    expect(help.text()).not.toContain("This session")
  })
})
