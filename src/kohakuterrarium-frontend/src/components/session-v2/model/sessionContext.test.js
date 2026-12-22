import { describe, expect, it, vi } from "vitest"
import { computed, defineComponent, h, ref } from "vue"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import SessionBar from "../bar/SessionBar.vue"
import { useConversationsStore } from "@/stores/conversations"
import { useProjectsStore } from "@/stores/projects"
import { sessionAPI } from "@/utils/api"

vi.mock("@/utils/uiPrefs", async (importOriginal) => {
  const store = new Map()
  return {
    ...(await importOriginal()),
    readLocalPref: (k) => store.get(k) ?? null,
    writeLocalPref: (k, v) => store.set(k, v),
  }
})

import { createSessionV2, provideSessionV2 } from "./sessionContext"

const make = (id = "s1") =>
  createSessionV2({ instance: computed(() => ({ id })), instanceId: ref(id), chat: {} })

describe("session v2 context", () => {
  it("renames the session from the header and shares its title with the caches", async () => {
    setActivePinia(createPinia())
    const conversations = useConversationsStore()
    conversations.rows = [{ id: "c", runtime_id: "s1", saved_name: "saved" }]
    const projects = useProjectsStore()
    projects.sessions = { p: { rows: [{ name: "saved" }] } }
    const setTitle = vi.spyOn(sessionAPI, "setTitle").mockResolvedValue({ data: {} })
    const instance = ref({ id: "s1", config_name: "Config", creatures: [{ name: "Agent" }] })
    const Host = defineComponent({
      setup() {
        provideSessionV2(createSessionV2({ instance, instanceId: ref("s1"), chat: {} }))
      },
      render: () => h(SessionBar),
    })
    const wrapper = mount(Host)
    try {
      expect(wrapper.text()).toContain("Config")
      await wrapper.get(".font-semibold").trigger("dblclick")
      await wrapper.get("input").setValue("New title")
      await wrapper.get("input").trigger("keydown", { key: "Enter" })
      expect(wrapper.find("input").exists()).toBe(false)
      await flushPromises()
      expect(setTitle).toHaveBeenCalledWith("saved", "New title")
      expect(conversations.rows[0].title).toBe("New title")
      expect(projects.sessions.p.rows[0].title).toBe("New title")
      expect(wrapper.text()).toContain("New title")
      conversations.rows[0].saved_name = null
      conversations.rows[0].title = ""
      instance.value.config_name = "Renamed agent"
      await flushPromises()
      expect(wrapper.text()).toContain("Renamed agent")
      await wrapper.get(".font-semibold").trigger("dblclick")
      expect(wrapper.find("input").exists()).toBe(false)
    } finally {
      wrapper.unmount()
      setTitle.mockRestore()
    }
  })
  it("keeps one widget open at a time and toggles it off on a second open", () => {
    const ctx = make()
    ctx.openWidget("agents")
    ctx.openWidget("drives")
    expect(ctx.widget.value).toBe("drives")
    ctx.openWidget("drives")
    expect(ctx.widget.value).toBe(null)
  })

  it("pins the open widget into the side view and opening a side view returns to Chat", () => {
    const ctx = make()
    ctx.setTab("status")
    ctx.openWidget("agents")
    ctx.pinWidget("agents")
    expect(ctx.widget.value).toBe(null)
    expect(ctx.side.value).toEqual({ kind: "widget", payload: { id: "agents" } })
    ctx.openWidget("search")
    ctx.openSide("canvas", { index: 2 })
    expect(ctx.tab.value).toBe("chat")
    expect(ctx.side.value.kind).toBe("canvas")
    expect(ctx.widget.value).toBe(null)
  })

  it("opens the add dialog on a kind and closes it", () => {
    const ctx = make()
    expect(ctx.addKind.value).toBe(null)
    ctx.openAdd("channel")
    expect(ctx.addKind.value).toBe("channel")
    ctx.openAdd()
    expect(ctx.addKind.value).toBe("creature")
    ctx.closeAdd()
    expect(ctx.addKind.value).toBe(null)
  })

  it("keeps one phone sheet; a widget, a side view or the add dialog replaces it", () => {
    const ctx = make()
    ctx.openSheet("model", { agent: "lead" })
    expect(ctx.sheet.value).toEqual({ kind: "model", payload: { agent: "lead" } })
    ctx.openSheet("menu")
    expect(ctx.sheet.value).toEqual({ kind: "menu", payload: {} })
    ctx.openWidget("agents")
    expect(ctx.sheet.value).toBe(null)
    ctx.openSheet("menu")
    ctx.openSide("terminal")
    expect(ctx.sheet.value).toBe(null)
    ctx.openSheet("menu")
    ctx.openAdd("creature")
    expect(ctx.sheet.value).toBe(null)
    ctx.openSheet("conversations")
    ctx.closeSheet()
    expect(ctx.sheet.value).toBe(null)
  })

  it("returns from a sheet to the one it was opened from", () => {
    const ctx = make()
    expect(ctx.sheetDepth.value).toBe(1)
    ctx.openSheet("menu")
    ctx.openSheet("agent", { name: "lead" })
    ctx.openSheet("model", { agent: "lead" })
    expect(ctx.sheetDepth.value).toBe(3)
    ctx.backSheet()
    expect(ctx.sheet.value).toEqual({ kind: "agent", payload: { name: "lead" } })
    ctx.backSheet()
    ctx.openWidget("jobs")
    expect([ctx.sheet.value, ctx.widget.value, ctx.sheetDepth.value]).toEqual([null, "jobs", 2])
    ctx.backSheet()
    expect([ctx.sheet.value?.kind, ctx.widget.value, ctx.sheetDepth.value]).toEqual([
      "menu",
      null,
      1,
    ])
    ctx.openSheet("model")
    ctx.closeSheet()
    expect([ctx.sheet.value, ctx.sheetDepth.value]).toEqual([null, 1])
  })

  it("starts over after a view that is not a sheet, and never stacks one sheet twice", () => {
    const ctx = make()
    ctx.openSheet("menu")
    ctx.openSheet("model")
    ctx.openSheet("menu")
    expect(ctx.sheetDepth.value).toBe(1)
    for (const leave of [() => ctx.openSide("terminal"), () => ctx.openAdd("creature")]) {
      ctx.openSheet("menu")
      ctx.openSheet("model")
      leave()
      ctx.openSheet("menu")
      expect(ctx.sheetDepth.value).toBe(1)
      ctx.closeSheet()
    }
  })

  it("on a phone shows a side view over the current tab", () => {
    const ctx = createSessionV2({
      instance: computed(() => ({ id: "p" })),
      instanceId: ref("p"),
      chat: {},
      phone: ref(true),
    })
    ctx.setTab("status")
    ctx.openSide("drive", { driveId: "d1" })
    expect(ctx.tab.value).toBe("status")
    expect(ctx.side.value).toEqual({ kind: "drive", payload: { driveId: "d1" } })
  })

  it("has no Workspace on a phone: picking it is ignored, a remembered one shows Chat until wide again", () => {
    const phone = ref(false)
    const ctx = createSessionV2({
      instance: computed(() => ({ id: "w" })),
      instanceId: ref("w"),
      chat: {},
      phone,
    })
    ctx.setTab("workspace")
    phone.value = true
    expect(ctx.tab.value).toBe("chat")
    ctx.setTab("status")
    ctx.setTab("workspace")
    expect(ctx.tab.value).toBe("status")
    ctx.setTab("workspace")
    phone.value = false
    expect(ctx.tab.value).toBe("status")
    ctx.setTab("workspace")
    phone.value = true
    expect(ctx.tab.value).toBe("chat")
    phone.value = false
    expect(ctx.tab.value).toBe("workspace")
  })

  it("remembers the tab per session", () => {
    make("a").setTab("debug")
    expect(make("a").tab.value).toBe("debug")
    expect(make("b").tab.value).toBe("chat")
  })
})
