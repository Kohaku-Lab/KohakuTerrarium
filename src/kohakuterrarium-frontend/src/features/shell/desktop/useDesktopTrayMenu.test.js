import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, reactive } from "vue"

const mocks = vi.hoisted(() => ({
  setTraySessions: vi.fn(async () => true),
  pickFolderNative: vi.fn(),
  openSessionScope: vi.fn(() => true),
  hasDesktopHost: vi.fn(() => true),
  list: [],
}))

vi.mock("@/platform/desktop/hostBridge", () => ({
  hasDesktopHost: mocks.hasDesktopHost,
  onHostReady: (listener) => {
    listener()
    return () => {}
  },
  pickFolderNative: mocks.pickFolderNative,
  setTraySessions: mocks.setTraySessions,
}))
vi.mock("@/features/attention/attentionNavigation", () => ({
  openSessionScope: mocks.openSessionScope,
}))
vi.mock("@/state/sessions/instances", () => ({ useInstancesStore: () => mocks.instances }))

import { OPEN_WORKSPACE_EVENT } from "@/features/shell/desktop/useDesktopOpen"
import {
  TRAY_ACTION_EVENT,
  buildTrayModel,
  shortTitle,
  useDesktopTrayMenu,
} from "@/features/shell/desktop/useDesktopTrayMenu"
import {
  clearAttentionRegistry,
  createAttentionState,
  publishAttention,
} from "@/state/attention/attention"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"
import { useTabsStore } from "@/state/tabs/tabs"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale, messages } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("zh-CN"))

function mountMenu() {
  return mount(
    defineComponent({
      setup() {
        useDesktopTrayMenu()
        return () => null
      },
    }),
  )
}

async function settle() {
  await vi.advanceTimersByTimeAsync(300)
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.clearAllMocks()
  setActivePinia(createPinia())
  localStorage.clear()
  mocks.hasDesktopHost.mockReturnValue(true)
  mocks.instances = reactive({
    list: [
      { id: "i1", graph_id: "g1", session_name: "Alpha" },
      { id: "i2", config_name: "Beta" },
    ],
  })
  clearAttentionRegistry()
  _resetWaitingForTests()
})

afterEach(() => {
  _resetWaitingForTests()
  vi.useRealTimers()
  clearAttentionRegistry()
})

describe("buildTrayModel", () => {
  it("lists each waiting scope once and every listed session by its best name", () => {
    const model = buildTrayModel(
      [
        { sessionId: "g1", who: "root", message: {} },
        { sessionId: "g1", who: "helper", message: null, asked: { count: 2 } },
        { sessionId: "symbiont:s", who: "Ada", message: {} },
      ],
      [
        { id: "i1", graph_id: "g1", session_name: "Alpha" },
        { id: "i2", config_name: "Beta" },
        { id: "i2", config_name: "Beta again" },
        { session_name: "no id" },
      ],
      ({ sessionId, who }) => `${sessionId}/${who}`,
    )
    expect(model.waiting).toEqual([
      { id: "g1", label: "g1/root (3)" },
      { id: "symbiont:s", label: "symbiont:s/Ada" },
    ])
    expect(model.sessions).toEqual([
      { id: "g1", label: "Alpha" },
      { id: "i2", label: "Beta" },
    ])
  })
})

it.each([
  ["Alpha", "Alpha"],
  ["a".repeat(36), "a".repeat(36)],
  ["a".repeat(37), `${"a".repeat(35)}…`],
  ["把".repeat(18), "把".repeat(18)],
  ["把".repeat(19), `${"把".repeat(17)}…`],
  ["Repair the login\n\nof the shop and then its tests", "Repair the login of the shop and th…"],
])("a title of the menu stays within its width", (title, shown) => {
  expect(shortTitle(title)).toBe(shown)
})

describe("useDesktopTrayMenu", () => {
  it("sends the session entries once, even when nothing about them changed", async () => {
    const wrapper = mountMenu()
    await settle()
    expect(mocks.setTraySessions).toHaveBeenCalledTimes(1)
    expect(mocks.setTraySessions).toHaveBeenLastCalledWith({
      waiting: [],
      sessions: [
        { id: "g1", label: "Alpha" },
        { id: "i2", label: "Beta" },
      ],
      labels: {
        show: "Show KohakuTerrarium",
        waiting: "Waiting for you",
        sessions: "Sessions",
        newSession: "New session",
        openFolder: "Open folder as session...",
        toggleHud: "Show or hide the creatures window",
        restartBackend: "Restart backend",
        exportDiagnostics: "Export diagnostics...",
        quit: "Quit",
        backendRunning: "Backend: running - {mb} MB",
        backendPhase: "Backend: {phase}",
        phaseStarting: "starting",
        phaseRunning: "running",
        phaseRestarting: "restarting",
        phaseFailed: "stopped",
      },
    })

    publishAttention("g1", "root", {
      ...createAttentionState(),
      pending: new Set(["ask"]),
    })
    publishAttention("g1", "root", {
      ...createAttentionState(),
      pending: new Set(["ask"]),
    })
    await settle()
    expect(mocks.setTraySessions).toHaveBeenCalledTimes(2)
    expect(mocks.setTraySessions.mock.calls[1][0].waiting).toEqual([
      { id: "g1", label: "Alpha · root" },
    ])

    publishAttention("g1", "root", { ...createAttentionState(), completed: 1 })
    await settle()
    expect(mocks.setTraySessions.mock.calls.at(-1)[0].waiting).toEqual([])
    wrapper.unmount()
  })

  it("re-sends localized tray labels with raw backend templates when locale switches to zh-CN", async () => {
    const wrapper = mountMenu()
    await settle()
    expect(mocks.setTraySessions).toHaveBeenCalledTimes(1)
    expect(mocks.setTraySessions.mock.calls[0][0].labels.show).toBe("Show KohakuTerrarium")

    useLocaleStore().setLocale("zh-CN")
    await settle()
    expect(mocks.setTraySessions).toHaveBeenCalledTimes(2)
    const words = messages["zh-CN"]
    expect(mocks.setTraySessions.mock.calls[1][0].labels).toEqual(
      Object.fromEntries(
        [
          "show",
          "waiting",
          "sessions",
          "newSession",
          "openFolder",
          "toggleHud",
          "restartBackend",
          "exportDiagnostics",
          "quit",
          "backendRunning",
          "backendPhase",
        ]
          .map((name) => [name, words[`tray.${name}`]])
          .concat([
            ["phaseStarting", "启动中"],
            ["phaseRunning", "运行中"],
            ["phaseRestarting", "重启中"],
            ["phaseFailed", "已停止"],
          ]),
      ),
    )
    wrapper.unmount()
  })

  it("follows the session list", async () => {
    const wrapper = mountMenu()
    await settle()
    mocks.instances.list = [{ id: "i3", session_name: "Gamma" }]
    await settle()
    expect(mocks.setTraySessions.mock.calls.at(-1)[0].sessions).toEqual([
      { id: "i3", label: "Gamma" },
    ])
    wrapper.unmount()
  })

  it("opens what waits in a session, and any other session in its own tab", async () => {
    const wrapper = mountMenu()
    publishAttention("g1", "root", {
      ...createAttentionState(),
      pending: new Set(["ask"]),
    })
    const act = (kind, id = "") =>
      window.dispatchEvent(new CustomEvent(TRAY_ACTION_EVENT, { detail: { kind, id } }))

    act("session", "g1")
    expect(useTabsStore().activeId).toBe("attach:g1")
    expect(mocks.openSessionScope).not.toHaveBeenCalled()
    act("session", "i2")
    expect(mocks.openSessionScope).toHaveBeenCalledWith("i2")
    wrapper.unmount()
  })

  it("opens the new-session dialog, with or without a folder from the OS dialog", async () => {
    const wrapper = mountMenu()
    const seen = []
    const listener = (event) => seen.push(event.detail.path)
    window.addEventListener(OPEN_WORKSPACE_EVENT, listener)
    const act = (kind) =>
      window.dispatchEvent(new CustomEvent(TRAY_ACTION_EVENT, { detail: { kind } }))

    act("new")
    expect(seen).toEqual([""])

    mocks.pickFolderNative.mockResolvedValue("C:\\work\\repo")
    act("folder")
    await vi.advanceTimersByTimeAsync(0)
    expect(seen).toEqual(["", "C:\\work\\repo"])

    mocks.pickFolderNative.mockResolvedValue(null)
    act("folder")
    await vi.advanceTimersByTimeAsync(0)
    expect(seen).toHaveLength(2)

    window.removeEventListener(OPEN_WORKSPACE_EVENT, listener)
    wrapper.unmount()
    act("new")
    expect(seen).toHaveLength(2)
  })
})
