import { mount } from "@vue/test-utils"
import { defineComponent, nextTick } from "vue"
import { beforeEach, describe, expect, it, onTestFinished, vi } from "vitest"

const { navigation, prefs, edgeState, i18n, shellState, submitReply } = vi.hoisted(() => ({
  navigation: vi.fn(),
  shellState: {},
  submitReply: vi.fn(),
  prefs: {
    systemNotifications: true,
    notifyWaiting: true,
    notifyCompletion: false,
    notificationPreview: true,
    attentionSound: false,
    soundWaiting: true,
    soundCompletion: false,
    faviconBadge: true,
    desktopAttention: true,
  },
  edgeState: { listener: undefined },
  i18n: {
    t: vi.fn((key, params = {}) => {
      const entries = Object.entries(params)
      return entries.length ? `${key}: ${entries.map(([k, v]) => `${k}=${v}`).join(", ")}` : key
    }),
  },
}))

vi.mock("@/state/attention/attention", async () => {
  const actual = await vi.importActual("@/state/attention/attention")
  return {
    ...actual,
    subscribeAttentionEdges: (listener) => {
      edgeState.listener = listener
      return () => {
        edgeState.listener = undefined
      }
    },
  }
})
vi.mock("@/state/attention/attentionPrefs", () => ({
  useAttentionPrefs: () => ({ state: prefs }),
}))
vi.mock("@/platform/desktop/useShellSettings", () => ({
  useShellSettings: () => ({ settings: { value: shellState } }),
}))
vi.mock("@/features/chat/store/chat", () => ({
  useChatStore: (scope) => ({ submitUIReply: (...args) => submitReply(scope, ...args) }),
}))
vi.mock("@/features/attention/attentionNavigation", () => ({
  navigateToAttention: navigation,
  attentionTargetLabel: ({ scope, tab }) => `${scope}/${tab}`,
  whoAsks: ({ tab }) => tab,
}))
// What waits in all: `lists.all` is `[{ id, scope }]` here.
const lists = vi.hoisted(() => ({ opened: vi.fn(), lead: vi.fn() }))
vi.mock("@/features/waiting/useWaiting", async () => {
  const { computed, ref } = await vi.importActual("vue")
  lists.all = ref([])
  lists.held = ref(true)
  const has = (id) => lists.all.value.some((one) => one.id === id)
  return {
    useWaiting: () => ({
      all: lists.all,
      count: computed(() => lists.all.value.length),
      held: computed(() => lists.held.value && lists.all.value.length > 0),
      showQuestion: (id) => has(id) && (lists.opened(id), true),
      lead: (asks) => asks.length > 0 && (lists.lead(asks), true),
      isOver: (id) => !has(id),
    }),
  }
})
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: i18n.t }) }))

import {
  clearAttentionRegistry,
  createAttentionState,
  publishAttention,
} from "@/state/attention/attention"

import { heardHere } from "@/features/attention/heard"
import { loadChatStores } from "@/features/chat/store/chatStores"

import { useAttentionEffects } from "./useAttentionEffects"

await loadChatStores()

function mountEffects() {
  return mount(
    defineComponent({
      setup() {
        useAttentionEffects()
        return () => null
      },
    }),
  )
}

describe("useAttentionEffects", () => {
  beforeEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    navigation.mockReset()
    lists.opened.mockReset()
    lists.lead.mockReset()
    lists.all.value = []
    lists.held.value = true
    edgeState.listener = undefined
    document.head.innerHTML =
      '<link rel="icon" href="/favicon.ico"><link rel="icon" href="/favicon.png">'
    Object.defineProperty(document, "hidden", { configurable: true, value: true })
    Object.defineProperty(document, "hasFocus", { configurable: true, value: () => false })
    Object.defineProperty(window, "isSecureContext", { configurable: true, value: true })
    Object.assign(prefs, {
      systemNotifications: true,
      notifyWaiting: true,
      notifyCompletion: false,
      notificationPreview: true,
      attentionSound: false,
      faviconBadge: true,
      desktopAttention: true,
    })
    i18n.t.mockClear()
    delete window.pywebview
  })

  it("notifies of a question once, in one window, and opens it where it says", () => {
    const Notification = vi.fn(function () {
      this.close = () => {}
    })
    Notification.permission = "granted"
    vi.stubGlobal("Notification", Notification)
    const open = vi.fn()
    const question = {
      scope: "g",
      tab: "ada",
      kind: "waiting-input",
      eventId: "q1",
      open,
      target: "Paint · ada",
    }
    const first = mountEffects()
    const listener = edgeState.listener
    listener(question)
    listener({ ...question, open: undefined })
    const second = mountEffects()
    edgeState.listener(question)
    expect(Notification).toHaveBeenCalledTimes(1)
    const said = Notification.mock.calls[0][1].body
    expect(said).toBe(i18n.t("attention.notify.waitingBody", { target: "Paint · ada" }))
    Notification.mock.instances[0].onclick()
    expect(open).toHaveBeenCalledTimes(1)
    expect(navigation).not.toHaveBeenCalled()
    edgeState.listener({ ...question, eventId: "q2" })
    expect(Notification).toHaveBeenCalledTimes(2)
    first.unmount()
    second.unmount()
  })

  it("tells who listens to a conversation what the call is that may run or not", async () => {
    vi.useFakeTimers()
    onTestFinished(() => vi.useRealTimers())
    Object.defineProperty(document, "hidden", { configurable: true, value: false })
    Object.defineProperty(document, "hasFocus", { configurable: true, value: () => true })
    const leave = heardHere("g", "ada")
    const w = mountEffects()
    edgeState.listener({
      scope: "g",
      tab: "ada",
      kind: "waiting-input",
      eventId: "call-1",
      tool: "bash",
      detail: `command: rm notes.md ${"x".repeat(900)}`,
      options: [{ id: "allow_once", label: "Allow once" }],
    })
    await vi.advanceTimersByTimeAsync(200)
    const told = i18n.t.mock.calls.find(([key]) => key === "said.asks")[1].text
    expect(told).toContain("rm notes.md")
    expect(told.length).toBeLessThan(400)
    leave()
    w.unmount()
  })

  it("takes a notification away once its question is answered somewhere, and opens that very one", async () => {
    const shown = []
    class FakeNotification {
      static permission = "granted"
      constructor() {
        this.close = vi.fn()
        shown.push(this)
      }
    }
    vi.stubGlobal("Notification", FakeNotification)
    vi.spyOn(window, "focus").mockImplementation(() => {})
    const wrapper = mountEffects()
    const asks = (eventId) =>
      edgeState.listener({ scope: "g", tab: "ada", kind: "waiting-input", eventId })
    asks("a1")
    asks("a2")
    lists.all.value = [{ id: "a1" }, { id: "a2" }]
    await nextTick()
    expect(shown.map((one) => one.close.mock.calls.length)).toEqual([0, 0])
    lists.all.value = [{ id: "a2" }]
    await nextTick()
    expect(shown.map((one) => one.close.mock.calls.length)).toEqual([1, 0])
    shown[1].onclick()
    expect(lists.opened).toHaveBeenCalledWith("a2")
    expect(navigation).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("is quiet in this browser about what the user sees asked in another window", () => {
    const Notification = vi.fn()
    Notification.permission = "granted"
    vi.stubGlobal("Notification", Notification)
    const question = { scope: "g", tab: "ada", kind: "waiting-input", eventId: "seen1" }
    const [front, atFront] = [mountEffects(), edgeState.listener]
    const [behind, atBehind] = [mountEffects(), edgeState.listener]
    Object.defineProperty(document, "hidden", { configurable: true, value: false })
    Object.defineProperty(document, "hasFocus", { configurable: true, value: () => true })
    atFront(question)
    Object.defineProperty(document, "hidden", { configurable: true, value: true })
    atBehind(question)
    expect(Notification).not.toHaveBeenCalled()
    front.unmount()
    behind.unmount()
  })

  it("notifies only enabled inactive edges and focuses the exact target on click", () => {
    const notifications = []
    class FakeNotification {
      static permission = "granted"
      constructor(title, options) {
        this.title = title
        this.options = options
        notifications.push(this)
      }
      close() {}
    }
    vi.stubGlobal("Notification", FakeNotification)
    const focus = vi.spyOn(window, "focus").mockImplementation(() => {})
    const wrapper = mountEffects()

    edgeState.listener({ scope: "graph-a", tab: "reviewer", kind: "completed" })
    edgeState.listener({ scope: "graph-a", tab: "reviewer", kind: "waiting-input" })
    expect(notifications).toHaveLength(1)

    notifications[0].onclick()
    expect(focus).toHaveBeenCalled()
    expect(navigation).toHaveBeenCalledWith({
      scope: "graph-a",
      tab: "reviewer",
      kind: "waiting-input",
    })
    wrapper.unmount()
  })

  it("composes localized bodies with the attention target and message preview", () => {
    const notifications = []
    class FakeNotification {
      static permission = "granted"
      constructor(title, options) {
        this.title = title
        this.options = options
        notifications.push(this)
      }
      close() {}
    }
    vi.stubGlobal("Notification", FakeNotification)
    prefs.notifyCompletion = true
    const wrapper = mountEffects()

    edgeState.listener({
      scope: "graph-a",
      tab: "reviewer",
      kind: "waiting-input",
      summary: "Deploy the staging build?",
    })
    edgeState.listener({
      scope: "graph-a",
      tab: "reviewer",
      kind: "completed",
      summary: "**All** checks passed: | Suite | Red | |---|--| | unit | 0 |",
    })
    expect(notifications).toHaveLength(2)
    expect(notifications[0].title).toBe("attention.notify.waitingTitle")
    expect(notifications[0].options.body).toBe(
      "attention.notify.waitingBodySummary: target=graph-a/reviewer, summary=Deploy the staging build?",
    )
    expect(notifications[1].title).toBe("attention.notify.completedTitle")
    expect(notifications[1].options.body).toBe(
      "attention.notify.completedBodySummary: target=graph-a/reviewer, summary=All checks passed: Suite Red unit 0",
    )
    wrapper.unmount()
  })

  it("falls back to plain bodies without a summary and honours the preview preference", () => {
    const notifications = []
    class FakeNotification {
      static permission = "granted"
      constructor(title, options) {
        this.title = title
        this.options = options
        notifications.push(this)
      }
      close() {}
    }
    vi.stubGlobal("Notification", FakeNotification)
    prefs.notifyCompletion = true
    const wrapper = mountEffects()

    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
    expect(notifications[0].options.body).toBe("attention.notify.waitingBody: target=graph-a/root")

    prefs.notificationPreview = false
    edgeState.listener({
      scope: "graph-a",
      tab: "root",
      kind: "completed",
      summary: "Hidden preview.",
    })
    expect(notifications[1].options.body).toBe(
      "attention.notify.completedBody: target=graph-a/root",
    )
    wrapper.unmount()
  })

  it("uses the desktop bridge without falling back to browser notifications", async () => {
    const request = vi.fn().mockResolvedValue(true)
    window.pywebview = {
      api: {
        get_desktop_capabilities: vi
          .fn()
          .mockResolvedValue({ surface: "desktop", protocol: 1, nativeAttention: true }),
        request_desktop_attention: request,
      },
    }
    const Notification = vi.fn()
    Notification.permission = "granted"
    vi.stubGlobal("Notification", Notification)
    const wrapper = mountEffects()
    await nextTick()
    await Promise.resolve()

    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
    await Promise.resolve()

    expect(request).toHaveBeenCalledWith()
    expect(Notification).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("shows what a Gem told in its own words, and opens the Gem on a click", async () => {
    const shown = { close: vi.fn() }
    const Notification = vi.fn(function () {
      return shown
    })
    Notification.permission = "granted"
    vi.stubGlobal("Notification", Notification)
    prefs.notifyWaiting = prefs.notifyCompletion = false
    const wrapper = mountEffects()
    await nextTick()
    const open = vi.fn()
    edgeState.listener({ kind: "told", title: "Ruby", body: "The tests pass.", open })
    expect(Notification).toHaveBeenCalledWith("Ruby", { body: "The tests pass." })
    shown.onclick()
    expect(open).toHaveBeenCalled()
    expect(navigation).not.toHaveBeenCalled()
    prefs.notificationPreview = false
    edgeState.listener({ kind: "told", title: "Ruby", body: "Secret", open })
    expect(Notification).toHaveBeenLastCalledWith("Ruby", { body: "" })
    wrapper.unmount()
  })

  it("shows it through the worker where a page may not, and opens what it is about", async () => {
    // Chrome on Android: the constructor is there and always throws.
    class Notification {
      static permission = "granted"
      constructor() {
        throw new TypeError("Illegal constructor")
      }
    }
    vi.stubGlobal("Notification", Notification)
    const pages = new EventTarget()
    const asked = []
    const worker = { showNotification: async (title, more) => asked.push({ title, ...more }) }
    const ready = Promise.resolve(worker)
    Object.assign(pages, { register: async () => {}, getRegistrations: async () => [], ready })
    Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: pages })
    const wrapper = mountEffects()
    const [ada, ben] = [vi.fn(), vi.fn()]
    edgeState.listener({ kind: "told", title: "Ada", body: "One.", open: ada })
    edgeState.listener({ kind: "told", title: "Ben", body: "Two.", open: ben })
    await vi.waitFor(() => expect(asked).toHaveLength(2))
    expect(asked[1]).toMatchObject({ title: "Ben", body: "Two." })
    pages.dispatchEvent(
      new MessageEvent("message", { data: { type: "kt-notice", ...asked[1].data } }),
    )
    expect([ada.mock.calls.length, ben.mock.calls.length]).toEqual([0, 1])
    wrapper.unmount()
    delete navigator.serviceWorker
  })

  describe("approval buttons on the system notification", () => {
    const gate = {
      scope: "graph-a",
      tab: "root",
      kind: "waiting-input",
      eventId: "gate1",
      prompt: "Allow tool: bash?",
      detail: "ls -la",
      options: [
        { id: "allow_once", label: "Allow once", style: "primary" },
        { id: "allow_session", label: "Always allow", style: "secondary" },
        { id: "deny", label: "Deny", style: "danger" },
      ],
    }

    async function mountWithShell(shell, { toastShown = true } = {}) {
      localStorage.clear()
      const toast = vi.fn().mockResolvedValue(toastShown)
      const plain = vi.fn().mockResolvedValue(true)
      window.pywebview = {
        api: {
          get_desktop_capabilities: vi.fn().mockResolvedValue({
            surface: "desktop",
            protocol: 1,
            notifications: true,
            notificationActions: shell.supported !== false,
          }),
          show_action_notification: toast,
          show_notification: plain,
        },
      }
      shellState.notifyActions = shell.enabled
      const wrapper = mountEffects()
      await nextTick()
      await Promise.resolve()
      return { toast, plain, wrapper }
    }

    beforeEach(() => {
      submitReply.mockReset()
      submitReply.mockReturnValue(true)
      delete shellState.notifyActions
    })

    it("offers the primary and deny answers, and sends the pressed one to the prompt", async () => {
      const { toast, plain, wrapper } = await mountWithShell({ enabled: true })

      edgeState.listener(gate)
      await Promise.resolve()

      const [title, body, actions, token] = toast.mock.calls[0]
      expect(title).toBe("Allow tool: bash?")
      expect(body).toBe("graph-a/root · ls -la")
      expect(actions).toEqual([
        { id: "allow_once", label: "Allow once" },
        { id: "deny", label: "Deny" },
      ])
      expect(plain).not.toHaveBeenCalled()

      window.dispatchEvent(
        new CustomEvent("kt:desktop-notification-action", { detail: { token, id: "deny" } }),
      )
      expect(submitReply).toHaveBeenCalledWith("graph-a", "root", "gate1", "deny")
      expect(navigation).not.toHaveBeenCalled()
      wrapper.unmount()
    })

    it("speaks the user's language for a tool approval", async () => {
      const { toast, wrapper } = await mountWithShell({ enabled: true })

      edgeState.listener({ ...gate, tool: "bash", subagent: "" })
      await Promise.resolve()

      const [title, , actions] = toast.mock.calls[0]
      const what = i18n.t("touch.ask.do.command", { what: "" })
      expect(title).toBe(i18n.t("chat.widget.allowThat", { tool: "bash", what, name: "" }))
      expect(title).not.toBe(gate.prompt)
      expect(actions).toEqual([
        { id: "allow_once", label: i18n.t("touch.ask.allow", { tool: "bash" }) },
        { id: "deny", label: i18n.t("touch.ask.deny", { tool: "bash" }) },
      ])
      wrapper.unmount()
    })

    it("opens the prompt when the notification body is clicked or the reply cannot be sent", async () => {
      const { toast, wrapper } = await mountWithShell({ enabled: true })

      edgeState.listener(gate)
      edgeState.listener({ ...gate, eventId: "gate2" })
      await Promise.resolve()
      const press = (call, id) =>
        window.dispatchEvent(
          new CustomEvent("kt:desktop-notification-action", {
            detail: { token: toast.mock.calls[call][3], id },
          }),
        )
      press(0, null)
      expect(navigation).toHaveBeenCalledTimes(1)
      expect(submitReply).not.toHaveBeenCalled()

      submitReply.mockReturnValue(false)
      press(1, "allow_once")
      expect(navigation).toHaveBeenCalledTimes(2)
      wrapper.unmount()
    })

    it("hides the tool's detail when previews are off", async () => {
      prefs.notificationPreview = false
      const { toast, wrapper } = await mountWithShell({ enabled: true })

      edgeState.listener(gate)
      await Promise.resolve()

      expect(toast.mock.calls[0][1]).toBe("graph-a/root")
      wrapper.unmount()
    })

    it("shows no buttons when the setting is off, and a plain notification when the shell has no better one", async () => {
      for (const shell of [{ enabled: false }, { enabled: true, supported: false }]) {
        const { toast, plain, wrapper } = await mountWithShell(shell)
        edgeState.listener(gate)
        await Promise.resolve()
        const { supported = true } = shell
        expect(toast.mock.calls.map((call) => call[2])).toEqual(supported ? [[]] : [])
        expect(plain).toHaveBeenCalledTimes(supported ? 0 : 1)
        wrapper.unmount()
      }

      const { toast, plain, wrapper } = await mountWithShell(
        { enabled: true },
        { toastShown: false },
      )
      edgeState.listener(gate)
      await vi.waitFor(() => expect(plain).toHaveBeenCalledTimes(1))
      expect(toast).toHaveBeenCalledTimes(1)
      wrapper.unmount()
    })

    it("offers no buttons for a prompt that is not a confirm, nor for a completion", async () => {
      const { toast, plain, wrapper } = await mountWithShell({ enabled: true })
      prefs.notifyCompletion = true

      edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
      edgeState.listener({ ...gate, kind: "completed" })
      await Promise.resolve()

      expect(toast.mock.calls.map((call) => call[2])).toEqual([[], []])
      expect(plain).not.toHaveBeenCalled()
      wrapper.unmount()
    })
  })

  it("sends enabled inactive edges to the shell's native notifications when it offers them", async () => {
    const show = vi.fn().mockResolvedValue(true)
    window.pywebview = {
      api: {
        get_desktop_capabilities: vi.fn().mockResolvedValue({
          surface: "desktop",
          protocol: 1,
          notifications: true,
        }),
        show_notification: show,
      },
    }
    const Notification = vi.fn()
    Notification.permission = "granted"
    vi.stubGlobal("Notification", Notification)
    const wrapper = mountEffects()
    await nextTick()
    await Promise.resolve()

    edgeState.listener({ scope: "graph-a", tab: "root", kind: "completed" })
    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
    await Promise.resolve()

    expect(show).toHaveBeenCalledTimes(1)
    expect(show).toHaveBeenCalledWith(
      "attention.notify.waitingTitle",
      "attention.notify.waitingBody: target=graph-a/root",
    )
    expect(Notification).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("shows the counts on the shell's tray and leads to what waits, else to what ended", async () => {
    const setCount = vi.fn().mockResolvedValue(true)
    window.pywebview = {
      api: {
        get_desktop_capabilities: vi
          .fn()
          .mockResolvedValue({ surface: "desktop", protocol: 1, trayBadge: true }),
        set_attention_state: setCount,
      },
    }
    clearAttentionRegistry()
    const wrapper = mountEffects()
    await nextTick()
    await Promise.resolve()
    await Promise.resolve()
    const none = { waiting: 0, held: false, failed: 0, running: 0, finished: 0 }
    expect(setCount).toHaveBeenLastCalledWith({ ...none, tip: "KohakuTerrarium" })

    publishAttention("graph-a", "root", { ...createAttentionState(), completed: 2 })
    publishAttention("graph-b", "helper", {
      ...createAttentionState(),
      processing: true,
      errors: 1,
    })
    lists.held.value = false
    lists.all.value = [{ id: "ask-1" }, { id: "ask-2" }]
    await nextTick()
    const counts = { failed: 1, running: 1, finished: 2 }
    const parts = { waiting: 2, failed: 1, running: 1, finished: 2 }
    const said = Object.entries(parts).map(([part, n]) => i18n.t(`tray.tip.${part}`, { n }))
    const tip = `KohakuTerrarium - ${said.join(i18n.t("tray.tip.and"))}`
    expect(setCount).toHaveBeenLastCalledWith({ waiting: 2, held: false, ...counts, tip })
    const calls = setCount.mock.calls.length
    publishAttention("graph-b", "helper", {
      ...createAttentionState(),
      processing: true,
      errors: 1,
    })
    expect(setCount.mock.calls.length).toBe(calls)

    window.dispatchEvent(new Event("kt:desktop-focus-attention"))
    expect(lists.lead.mock.lastCall[0]).toHaveLength(2)
    lists.all.value = []
    window.dispatchEvent(new Event("kt:desktop-focus-attention"))
    expect(navigation).toHaveBeenLastCalledWith({ scope: "graph-a", tab: "root" })

    clearAttentionRegistry()
    window.dispatchEvent(new Event("kt:desktop-focus-attention"))
    expect(navigation).toHaveBeenCalledTimes(1)
    wrapper.unmount()
    window.dispatchEvent(new Event("kt:desktop-focus-attention"))
    expect(navigation).toHaveBeenCalledTimes(1)
    clearAttentionRegistry()
  })

  it("tells VS Code around the page, and opens what its message or status bar was pressed for", async () => {
    const told = []
    const heard = {}
    window.ktEditor = {
      tell: (kind, fields) => told.push({ kind, ...fields }),
      on: (kind, listener) => {
        heard[kind] = listener
        return () => delete heard[kind]
      },
    }
    clearAttentionRegistry()
    const wrapper = mountEffects()
    edgeState.listener({ scope: "graph-a", tab: "root", kind: "completed" })
    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
    const notes = told.filter(({ kind }) => kind === "notify")
    expect(notes).toHaveLength(1)
    edgeState.listener({ kind: "told", eventId: "t1", title: "Amber", body: "The backup is done." })
    const said = told.findLast(({ kind }) => kind === "notify")
    expect(said.text).toContain("Amber")
    expect(said.text).toContain("The backup is done.")
    heard.notified({ id: notes[0].id })
    expect(navigation.mock.calls.at(-1)[0]).toMatchObject({ scope: "graph-a", tab: "root" })

    publishAttention("graph-b", "helper", { ...createAttentionState(), processing: true })
    lists.all.value = [{ id: "ask-1" }]
    await nextTick()
    expect(told.at(-1)).toEqual({
      kind: "status",
      counts: { waiting: 1, held: true, failed: 0, running: 1, finished: 0 },
    })
    heard.attend()
    expect(lists.lead).toHaveBeenCalledTimes(1)
    wrapper.unmount()
    expect(heard).toEqual({})
    clearAttentionRegistry()
    delete window.ktEditor
  })

  it("stays silent on the desktop when the shell has no notifications or the user opted out", async () => {
    const show = vi.fn().mockResolvedValue(true)
    window.pywebview = {
      api: {
        get_desktop_capabilities: vi
          .fn()
          .mockResolvedValue({ surface: "desktop", protocol: 1, notifications: false }),
        show_notification: show,
      },
    }
    const wrapper = mountEffects()
    await nextTick()
    await Promise.resolve()

    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
    prefs.systemNotifications = false
    window.pywebview.api.get_desktop_capabilities.mockResolvedValue({
      surface: "desktop",
      protocol: 1,
      notifications: true,
    })
    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })
    await Promise.resolve()

    expect(show).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("unlocks audio when sound becomes enabled on the same user gesture", async () => {
    const oscillators = []
    class FakeAudioContext {
      constructor() {
        this.state = "running"
        this.currentTime = 0
        this.destination = {}
      }
      resume = vi.fn().mockResolvedValue()
      close = vi.fn().mockResolvedValue()
      createOscillator() {
        const oscillator = {
          frequency: { value: 0 },
          connect: vi.fn(),
          start: vi.fn(),
          stop: vi.fn(),
        }
        oscillators.push(oscillator)
        return oscillator
      }
      createGain() {
        return {
          gain: {
            setValueAtTime: vi.fn(),
            exponentialRampToValueAtTime: vi.fn(),
          },
          connect: vi.fn(),
        }
      }
    }
    window.AudioContext = FakeAudioContext
    const wrapper = mountEffects()

    prefs.attentionSound = true
    document.dispatchEvent(new Event("kt:attention-audio-unlock"))
    await nextTick()
    edgeState.listener({ scope: "graph-a", tab: "root", kind: "waiting-input" })

    expect(oscillators).toHaveLength(1)
    wrapper.unmount()
  })

  it("retries resuming a suspended audio context on later gestures", async () => {
    const resume = vi.fn().mockRejectedValueOnce(new Error("blocked")).mockResolvedValue()
    class FakeAudioContext {
      constructor() {
        this.state = "suspended"
        this.currentTime = 0
        this.destination = {}
      }
      resume = resume
      close = vi.fn().mockResolvedValue()
    }
    window.AudioContext = FakeAudioContext
    prefs.attentionSound = true
    const wrapper = mountEffects()

    document.dispatchEvent(new Event("kt:attention-audio-unlock"))
    await Promise.resolve()
    document.dispatchEvent(new PointerEvent("pointerdown"))

    expect(resume).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it("restores the original favicon when attention clears", async () => {
    const wrapper = mountEffects()
    lists.all.value = [{ id: "ask" }]
    await nextTick()
    expect([...document.querySelectorAll('link[rel~="icon"]')].map((icon) => icon.href)).toEqual([
      expect.stringContaining("data:image/svg+xml"),
      expect.stringContaining("data:image/svg+xml"),
    ])

    wrapper.unmount()
    expect(
      [...document.querySelectorAll('link[rel~="icon"]')].map((icon) => icon.getAttribute("href")),
    ).toEqual(["/favicon.ico", "/favicon.png"])
  })
})
