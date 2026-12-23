/**
 * Two creatures of the same config_name must NOT share Pinia state.
 *
 * Each store is a per-scope Pinia factory; AttachTab provides
 * ``kt:scope`` and the descendants land on a per-instance store. These
 * tests instantiate stores with explicit scopes.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, getActivePinia, setActivePinia } from "pinia"

import {
  _resetForTests,
  acquireScope,
  releaseScope,
  registerScopeDisposer,
} from "@/platform/scope/useScope"
import { useChatStore } from "@/features/chat/store/chat"
import { useMessagesStore } from "@/features/attention/store/messages"
import { useStatusStore } from "@/features/session/store/status"
import { useEditorStore } from "@/features/editor/store/editor"
import { useEventStreamStore } from "@/features/history/store/eventStream"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { useDrivesStore } from "@/features/drives/store/drives"
import { useTurnRollupStore } from "@/features/chat/store/turnRollup"
import { useTraceTimelineStore } from "@/features/history/store/traceTimeline"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"

beforeEach(() => {
  const map = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    clear: () => map.clear(),
    get length() {
      return map.size
    },
    key: (i) => Array.from(map.keys())[i] ?? null,
  })
  setActivePinia(createPinia())
  _resetForTests()
})

afterEach(() => {
  vi.unstubAllGlobals()
  _resetForTests()
})

describe("per-scope chat store", () => {
  it("two scopes have independent message maps", () => {
    const a = useChatStore("general_aaaa1111")
    const b = useChatStore("general_bbbb2222")
    a.messagesByTab.general = [{ role: "user", content: "hi from A" }]
    b.messagesByTab.general = [{ role: "user", content: "hi from B" }]
    expect(a.messagesByTab.general[0].content).toBe("hi from A")
    expect(b.messagesByTab.general[0].content).toBe("hi from B")
  })

  it("default scope is shared", () => {
    const a = useChatStore() // no scope, no Vue setup → default
    const b = useChatStore() // same default
    a.messagesByTab.test = [{ role: "user", content: "x" }]
    expect(b.messagesByTab.test).toEqual([{ role: "user", content: "x" }])
  })

  it("scoped store identifies as `chat:<scope>` in Pinia devtools", () => {
    const a = useChatStore("creature_abc")
    expect(a.$id).toBe("chat:creature_abc")
  })
})

describe("per-scope status store", () => {
  it("running jobs don't bleed between scopes", () => {
    const a = useStatusStore("c1")
    const b = useStatusStore("c2")
    a.runningJobs.push({ jobId: "ja", name: "bash", type: "tool", startTime: 0, elapsed: 0 })
    expect(b.runningJobs).toEqual([])
  })
})

describe("scope propagation across cross-store actions", () => {
  // Pins ``scopeOfStoreId(this.$id)`` propagation in
  // ``chat._handleActivity`` / ``initForInstance`` /
  // ``resetForRouteSwitch`` / ``_handleChannelMessage``. A future
  // change that forgets to thread the scope through one of those
  // callsites would break the per-attach isolation silently — this
  // test catches the regression by checking that token writes via a
  // chat action land on the scoped status store, not the default.
  it("chat._handleActivity routes activity to the SCOPED status store, not the default", () => {
    const chatA = useChatStore("creature_aaaa")
    chatA._handleActivity("creature_aaaa", {
      activity_type: "tool_start",
      name: "bash",
      job_id: "j1",
    })

    // Scoped status store sees the job.
    const statusA = useStatusStore("creature_aaaa")
    expect(statusA.runningJobs.map((j) => j.jobId)).toEqual(["j1"])
    statusA._clearElapsedTimer()

    // Default status store stays untouched.
    const statusDefault = useStatusStore()
    expect(statusDefault.runningJobs).toEqual([])

    // A second scope is also unaffected.
    const statusB = useStatusStore("creature_bbbb")
    expect(statusB.runningJobs).toEqual([])
  })

  it("chat._handleActivity in DEFAULT scope routes to default status", () => {
    const chatDefault = useChatStore()
    chatDefault._handleActivity("creature_x", {
      activity_type: "token_usage",
      prompt_tokens: 7,
    })
    const statusDefault = useStatusStore()
    expect(statusDefault.recentEvents.map((e) => e.type)).toEqual(["token_usage"])

    // Per-scope status store stays untouched — singleton activity
    // doesn't bleed sideways into a scoped namespace.
    const statusOther = useStatusStore("creature_other")
    expect(statusOther.recentEvents).toEqual([])
  })
})

describe("per-scope messages store", () => {
  it("channel messages don't bleed between scopes", () => {
    const a = useMessagesStore("t1")
    const b = useMessagesStore("t2")
    a.addChannelMessage("tasks", { sender: "A", content: "x", timestamp: "" })
    expect(b.getChannelMessages("tasks")).toEqual([])
  })
})

describe("scope ref-counting + disposers", () => {
  it("keeps repeated registration of the same disposer idempotent", () => {
    const fn = vi.fn()
    registerScopeDisposer("same-disposer", fn)
    registerScopeDisposer("same-disposer", fn)
    releaseScope("same-disposer")
    expect(fn).toHaveBeenCalledTimes(1)
  })
  it("deletes all scoped state only on final release and reopens cleanly", () => {
    const pinia = getActivePinia()
    const scope = "release-state"
    acquireScope(scope)
    acquireScope(scope)
    const factories = [
      useChatStore,
      useEditorStore,
      useMessagesStore,
      useStatusStore,
      useEventStreamStore,
      useCanvasStore,
      useDrivesStore,
      useTurnRollupStore,
      useTraceTimelineStore,
      useSessionDetailStore,
    ]
    const stores = factories.map((factory) => factory(scope))
    stores[0].messagesByTab.worker = [{ content: "x".repeat(100000) }]
    stores[1].openFiles["/file.txt"] = { content: "old", dirty: false }
    const sibling = useChatStore("release-sibling")
    sibling.messagesByTab.worker = [{ content: "keep" }]
    const singleton = useChatStore()
    singleton.messagesByTab.worker = [{ content: "default" }]
    releaseScope(scope)
    expect(useChatStore(scope)).toBe(stores[0])
    expect(stores[0].messagesByTab.worker[0].content).toHaveLength(100000)
    releaseScope(scope)
    for (const store of stores) expect(Object.hasOwn(pinia.state.value, store.$id)).toBe(false)
    expect(sibling.messagesByTab.worker[0].content).toBe("keep")
    expect(singleton.messagesByTab.worker[0].content).toBe("default")
    acquireScope(scope)
    expect(useChatStore(scope).messagesByTab).toEqual({})
    expect(useEditorStore(scope).openFiles).toEqual({})
    releaseScope(scope)
    releaseScope("release-sibling")
  })

  it("cleans the owning Pinia when another instance becomes active", () => {
    const owner = getActivePinia()
    acquireScope("owner-pinia")
    const store = useChatStore("owner-pinia")
    store.messagesByTab.worker = [{ content: "old" }]
    const other = createPinia()
    setActivePinia(other)
    releaseScope("owner-pinia")
    expect(Object.hasOwn(owner.state.value, store.$id)).toBe(false)
    expect(other.state.value).toEqual({})
  })

  it("acquire/release fires disposer when count hits zero", () => {
    const fn = vi.fn()
    registerScopeDisposer("scope-1", fn)
    acquireScope("scope-1")
    acquireScope("scope-1")
    releaseScope("scope-1")
    expect(fn).not.toHaveBeenCalled()
    releaseScope("scope-1")
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it("same scope reused after re-acquire registers a fresh disposer", () => {
    const fn1 = vi.fn()
    registerScopeDisposer("scope-1", fn1)
    acquireScope("scope-1")
    releaseScope("scope-1")
    expect(fn1).toHaveBeenCalledTimes(1)

    const fn2 = vi.fn()
    registerScopeDisposer("scope-1", fn2)
    acquireScope("scope-1")
    releaseScope("scope-1")
    expect(fn2).toHaveBeenCalledTimes(1)
  })

  it("disposing a scope runs the chat store's _cleanup (WS released)", () => {
    const a = useChatStore("disposable-1")
    a.wsStatus = "open"
    a._ws = { close: vi.fn(), onopen: null, onmessage: null, onclose: null, onerror: null }
    acquireScope("disposable-1")
    releaseScope("disposable-1")
    // _cleanup nulls the WS handle and flips status back to "closed".
    expect(a._ws).toBeNull()
    expect(a.wsStatus).toBe("closed")
  })
})
