import { describe, expect, it, vi } from "vitest"
import { computed, defineComponent, h, ref } from "vue"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import SessionBar from "@/features/session/bar/SessionBar.vue"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useProjectsStore } from "@/features/shell/store/projects"
import { sessionAPI } from "@/platform/api/api"

vi.mock("@/platform/prefs/uiPrefs", async (importOriginal) => {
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
    // The pinned one was only behind the canvas; every session shows it until it is closed.
    ctx.closeSide()
    expect(ctx.side.value.payload).toEqual({ id: "agents" })
    ctx.openWidget("agents")
    expect(ctx.widget.value).toBe(null)
    const other = make("s2")
    expect(other.side.value.payload).toEqual({ id: "agents" })
    other.closeSide()
    expect([ctx.side.value, other.side.value]).toEqual([null, null])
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

  describe("on a phone", () => {
    const phoneCtx = (phone = ref(true)) =>
      createSessionV2({
        instance: computed(() => ({ id: "p" })),
        instanceId: ref("p"),
        chat: {},
        phone,
      })
    const looks = (ctx) => ({
      tab: ctx.tab.value,
      sheet: ctx.sheet.value?.kind || null,
      widget: ctx.widget.value,
      side: ctx.side.value?.kind || null,
      depth: ctx.sheetDepth.value,
    })
    const CHAT = { tab: "chat", sheet: null, widget: null, side: null, depth: 1 }

    it("returns from a sheet to the one it was opened from, a widget being one of them", () => {
      const ctx = phoneCtx()
      ctx.openSheet("inside")
      ctx.openSheet("agent", { name: "lead" })
      ctx.openSheet("model", { agent: "lead" })
      expect(looks(ctx)).toEqual({ ...CHAT, sheet: "model", depth: 3 })
      ctx.backSheet()
      expect(ctx.sheet.value).toEqual({ kind: "agent", payload: { name: "lead" } })
      ctx.backSheet()
      ctx.openWidget("jobs")
      expect(looks(ctx)).toEqual({ ...CHAT, widget: "jobs", depth: 2 })
      ctx.backSheet()
      expect(looks(ctx)).toEqual({ ...CHAT, sheet: "inside" })
      ctx.openSheet("model")
      ctx.closeSheet()
      expect(looks(ctx)).toEqual(CHAT)
    })

    it("lays pages over the sheet they were opened from and shows it again after them", () => {
      const ctx = phoneCtx()
      ctx.openSheet("inside")
      ctx.setTab("status")
      ctx.openSheet("agent", { name: "lead" })
      expect(looks(ctx)).toEqual({ ...CHAT, tab: "status", sheet: "agent" })
      ctx.closeSheet()
      ctx.openSide("drive", { driveId: "d1" })
      expect(looks(ctx)).toEqual({ ...CHAT, tab: "status", side: "drive" })
      ctx.closeSide()
      ctx.closeSide()
      expect(looks(ctx)).toEqual({ ...CHAT, sheet: "inside" })
    })

    it("clears everything over the chat when the chat is asked for", () => {
      const ctx = phoneCtx()
      ctx.openSheet("inside")
      ctx.openWidget("jobs")
      ctx.openSide("terminal")
      ctx.setTab("chat")
      expect(looks(ctx)).toEqual(CHAT)
      expect(ctx.layers.value).toEqual([])
    })

    it("has no Workspace, and does not change the tab a wide screen remembers", () => {
      const phone = ref(false)
      const ctx = phoneCtx(phone)
      ctx.setTab("workspace")
      phone.value = true
      expect(ctx.tab.value).toBe("chat")
      ctx.setTab("workspace")
      expect(ctx.tab.value).toBe("chat")
      ctx.setTab("status")
      expect(ctx.tab.value).toBe("status")
      phone.value = false
      expect(ctx.tab.value).toBe("workspace")
    })
  })

  it("remembers the tab per session", () => {
    make("a").setTab("debug")
    expect(make("a").tab.value).toBe("debug")
    expect(make("b").tab.value).toBe("chat")
  })
})
