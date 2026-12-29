import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, getActivePinia, setActivePinia } from "pinia"
import { markRaw } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import PopoutApp from "@/features/shell/popout/PopoutApp.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { useHostsStore } from "@/platform/hosts/hosts"
import { _resetForTests } from "@/platform/scope/useScope"
import { pageShutOut, serverSilent } from "@/platform/ws/serverSilent"

const AuthGate = { template: "<div><slot /></div>" }
const AttachTab = {
  props: ["tab"],
  template: '<div data-test="attach" :data-target="tab.target" :data-kind="tab.kind" />',
}
const ToastCenter = { template: '<div data-test="toasts" />' }

function mountApp(scope = "graph-7") {
  return mount(PopoutApp, {
    props: { scope },
    global: { plugins: [getActivePinia()], stubs: { AuthGate, AttachTab, ToastCenter } },
  })
}

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  _resetForTests()
  serverSilent.value = pageShutOut.value = false
  vi.unstubAllGlobals()
  delete window.__TAURI_INTERNALS__
})

describe("PopoutApp", () => {
  it("owns its visible chat while the observation reconnects and releases it on close", async () => {
    const chat = useChatStore("graph-7")
    const socket = { close: vi.fn() }
    chat._ws = markRaw(socket)
    chat._instanceId = "graph-7"
    chat._instanceType = "terrarium"
    chat.tabs = ["alice", "bob"]
    chat.activeTab = "alice"
    const wrapper = mountApp()
    try {
      await flushPromises()
      chat.activeTab = "bob"
      await flushPromises()
      expect(chat.activeTab).toBe("bob")
      expect(socket.close).not.toHaveBeenCalled()
      expect(useChatStore("graph-7")).toBe(chat)
      useHostsStore().activeHostId = "other-host"
      await flushPromises()
      expect(socket.close).not.toHaveBeenCalled()
      expect(useChatStore("graph-7")).toBe(chat)
    } finally {
      wrapper.unmount()
    }
    expect(socket.close).toHaveBeenCalledTimes(1)
  })

  it("shows the one session it was opened for and tells the shell the page is running", async () => {
    const invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
    const wrapper = mountApp()
    const chat = useChatStore("graph-7")
    chat.wsStatus = "open"
    const close = vi.fn()
    chat._ws = { close, onopen: null, onmessage: null, onclose: null, onerror: null }
    await flushPromises()

    const attach = wrapper.find('[data-test="attach"]')
    expect(attach.attributes("data-target")).toBe("graph-7")
    expect(attach.attributes("data-kind")).toBe("attach")
    expect(wrapper.find('[data-test="toasts"]').exists()).toBe(true)
    expect(invoke).toHaveBeenCalledWith("popout_ack", {})
    wrapper.unmount()
    expect(close).toHaveBeenCalledOnce()
    expect(chat._ws).toBeNull()
    expect(chat.wsStatus).toBe("closed")
  })

  it("closes with Ctrl+W and hands its session back, as with the button of the window", async () => {
    const invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
    const wrapper = mountApp()
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "w", ctrlKey: true }))
    expect(invoke).toHaveBeenCalledWith("popout_return", { args: [true] })
    wrapper.unmount()
  })

  it("says what is the matter with KT and offers nothing that only the main window may do", async () => {
    window.__TAURI_INTERNALS__ = { invoke: vi.fn(async () => true) }
    const wrapper = mountApp()
    const line = () => wrapper.find('[data-test="server-silent"]')
    const banner = () => wrapper.find('[data-test="backend-banner"]')
    const shell = async (state) => {
      window.dispatchEvent(new CustomEvent("kt:desktop-backend-state", { detail: { state } }))
      await flushPromises()
    }
    try {
      serverSilent.value = pageShutOut.value = true
      await flushPromises()
      expect(line().exists()).toBe(true)
      expect(line().find('[data-test="server-silent-start"]').exists()).toBe(true)
      expect(line().find("button").exists()).toBe(false)
      for (const state of ["restarting", "failed"]) {
        await shell(state)
        expect(line().exists()).toBe(false)
        expect(banner().exists()).toBe(true)
        expect(banner().find("button").exists()).toBe(false)
        expect(banner().find('[data-banner="elsewhere"]').exists()).toBe(state === "failed")
      }
    } finally {
      await shell("running")
      wrapper.unmount()
    }
  })

  it("has no top bar, draggable handle or channel of its own", async () => {
    const invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
    const channel = vi.fn()
    vi.stubGlobal("BroadcastChannel", channel)
    const wrapper = mountApp()
    await flushPromises()

    expect(wrapper.find('[data-test="popout-tab"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="popout-title"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="popout-return"]').exists()).toBe(false)
    expect(wrapper.find('[draggable="true"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="attach"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="toasts"]').exists()).toBe(true)
    expect(channel).not.toHaveBeenCalled()
    expect(invoke.mock.calls.map(([name]) => name)).not.toContain("popout_return")
    wrapper.unmount()
  })
})
