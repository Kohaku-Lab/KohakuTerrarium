import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { ElMessage } from "element-plus"

vi.mock("@/platform/api/api", () => ({
  sessionAPI: {
    listOpen: vi.fn(),
    endConversation: vi.fn(),
    setTitle: vi.fn(),
  },
}))

import { useAuthStore } from "@/platform/hosts/auth"
import { useConversationsStore } from "./conversations"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useInstancesStore } from "./instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { sessionAPI } from "@/platform/api/api"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  sessionAPI.listOpen.mockResolvedValue([])
  sessionAPI.endConversation.mockResolvedValue({ status: "ended" })
  sessionAPI.listActive = vi.fn().mockResolvedValue([])
  const auth = useAuthStore()
  auth.sameOriginUser = null
})

describe("conversations store: a server that reads its session files first", () => {
  afterEach(() => vi.useRealTimers())

  it("knows what runs before the whole list is there, and what starts meanwhile", async () => {
    vi.useFakeTimers()
    const store = useConversationsStore()
    const live = (id) => ({ id, runtime_id: id, is_live: true })
    const whole = promiseWithResolvers()
    let running = [live("a")]
    sessionAPI.listOpen.mockImplementation((ask) => (ask?.running ? running : whole.promise))
    const first = store.fetchAll()
    await vi.advanceTimersByTimeAsync(1000)
    expect(store.liveRows.map((row) => row.id)).toEqual(["a"])
    expect([store.runningKnown, store.asked]).toEqual([true, false])
    running = [live("a"), live("b")]
    void store.fetchAll()
    await vi.advanceTimersByTimeAsync(0)
    expect(store.liveRows.map((row) => row.id)).toEqual(["a", "b"])
    // An early answer that comes late does not hide the saved ones.
    const late = promiseWithResolvers()
    sessionAPI.listOpen.mockReturnValueOnce(late.promise)
    void store.fetchAll()
    whole.resolve([live("a"), live("b"), { id: "saved", is_live: false }])
    await first
    late.resolve([live("a")])
    await vi.advanceTimersByTimeAsync(0)
    expect(store.rows.map((row) => row.id)).toEqual(["a", "b", "saved"])
  })
})

describe("conversations store: only what changed", () => {
  const row = (id, over = {}) => ({ id, is_live: false, last_active: `2026-01-0${id}`, ...over })

  it("puts news into the rows it has, and asks from where they stand", async () => {
    const store = useConversationsStore()
    const news = (mark, over) => ({ mark, whole: false, rows: [], gone: [], ...over })
    const marks = () => sessionAPI.listOpen.mock.calls.map(([ask]) => ask.since)
    sessionAPI.listOpen.mockResolvedValueOnce(
      news("m1", { whole: true, rows: [row("3"), row("2"), row("1")] }),
    )
    await store.fetchAll()
    const before = [...store.rows]
    sessionAPI.listOpen.mockResolvedValueOnce(news("m1"))
    await store.fetchAll()
    const changed = row("1", { last_active: "2026-01-09", title: "New" })
    sessionAPI.listOpen.mockResolvedValueOnce(news("m2", { rows: [changed], gone: ["2"] }))
    await store.fetchAll()
    expect(store.rows.map((one) => [one.id, one.title])).toEqual([
      ["1", "New"],
      ["3", before[0].title],
    ])
    // A row without news stays the same object, so nothing of it is drawn again.
    expect(store.rows[1]).toBe(before[0])
    sessionAPI.listOpen.mockResolvedValueOnce(news("m3", { whole: true, rows: [row("4")] }))
    await store.fetchAll()
    expect(store.rows.map((one) => one.id)).toEqual(["4"])
    expect(marks()).toEqual(["", "m1", "m1", "m2"])
  })
})

describe("conversations store", () => {
  it("drops open snapshots crossing either end of a rename and accepts later server names", async () => {
    const store = useConversationsStore()
    const old = { id: "g", runtime_id: "g", saved_name: "saved", is_live: true, config_name: "Old" }
    sessionAPI.listOpen.mockResolvedValue([old])
    await store.fetchAll()
    const title = useSessionTitle({ target: () => "g" })
    const original = store.rows[0]
    const first = promiseWithResolvers()
    sessionAPI.listOpen.mockReturnValueOnce(first.promise)
    const before = store.fetchAll()
    const saving = promiseWithResolvers()
    sessionAPI.setTitle.mockReturnValueOnce(saving.promise)
    const rename = title.rename("New")
    first.resolve([old])
    await before
    expect(store.rows[0]).toBe(original)
    const during = promiseWithResolvers()
    sessionAPI.listOpen.mockReturnValueOnce(during.promise)
    const midflight = store.fetchAll()
    saving.resolve({})
    await rename
    during.resolve([old])
    await midflight
    expect(title.label.value).toBe("New")
    sessionAPI.listOpen.mockResolvedValue([{ ...old, title: "Later", config_name: "Later" }])
    await store.fetchAll()
    expect(title.label.value).toBe("Later")
  })
  it("keeps the session of a Gem apart from the conversations of the user", async () => {
    const store = useConversationsStore()
    const kept_by = { kind: "gem", id: "ruby" }
    sessionAPI.listOpen.mockResolvedValue([
      { id: "a", runtime_id: "ga", is_live: true },
      { id: "b", runtime_id: "gb", is_live: true, kept_by },
      { id: "c", runtime_id: null, is_live: false, kept_by },
    ])
    await store.fetchAll()
    expect(store.liveRows.map((row) => row.id)).toEqual(["a", "b"])
    expect(store.ownLiveRows.map((row) => row.id)).toEqual(["a"])
    expect(store.ownRows.map((row) => row.id)).toEqual(["a"])
    expect([...store.keptRuntimeIds]).toEqual(["gb"])
  })
  it("knows once the server was asked, also when that failed, and forgets it with another server", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {})
    const store = useConversationsStore()
    sessionAPI.listOpen.mockRejectedValueOnce(new Error("offline"))
    const first = store.fetchAll()
    expect(store.asked).toBe(false)
    await first
    expect(store.asked).toBe(true)

    const hosts = useHostsStore()
    hosts.hosts = [{ id: "other", name: "Other", url: "http://other", token: "", adminToken: "" }]
    hosts.activeHostId = "other"
    const next = store.fetchAll()
    expect(store.asked).toBe(false)
    await next
    expect(store.asked).toBe(true)
  })
  it("maps the backend list without guessing which historical rows are closed", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const createSession = vi.spyOn(tabs, "createSession")
    sessionAPI.listOpen.mockResolvedValue([
      {
        id: "saved-one",
        runtime_id: null,
        saved_name: "saved-one",
        title: "My session",
        config_name: "Pvpn",
        type: "terrarium",
        status: "completed",
        is_live: false,
        pwd: "Z:\\Vulter",
        node_id: "_host",
        creatures: [{ name: "root" }],
        last_active: 123,
        waiting: ["root"],
        parts_away: ["quarry"],
        asks: [{ creature: "root", id: "q1", tool: "bash", subagent: "", text: "ls" }],
      },
    ])

    await store.fetchAll()

    expect(store.rows).toEqual([
      expect.objectContaining({
        id: "saved-one",
        conversation_id: "saved-one",
        title: "My session",
        runtime_id: null,
        config_name: "Pvpn",
        type: "terrarium",
        status: "completed",
        is_live: false,
        waiting: ["root"],
        parts_away: ["quarry"],
        asks: [expect.objectContaining({ creature: "root", tool: "bash", text: "ls" })],
      }),
    ])
    expect(createSession).not.toHaveBeenCalled()
  })

  it("removes a stopped or disconnected runtime from the visible rail", async () => {
    const store = useConversationsStore()
    sessionAPI.listOpen
      .mockResolvedValueOnce([
        {
          id: "conversation-one",
          runtime_id: "runtime-one",
          is_live: true,
          status: "running",
        },
      ])
      .mockResolvedValueOnce([
        {
          id: "conversation-one",
          runtime_id: null,
          is_live: false,
          status: "paused",
        },
      ])

    await store.fetchAll()
    expect(store.liveRows.map((row) => row.id)).toEqual(["conversation-one"])

    await store.fetchAll({ force: true })
    expect(store.rows.map((row) => row.id)).toEqual(["conversation-one"])
    expect(store.liveRows).toEqual([])
  })

  it("keeps a locally stopped runtime hidden from a request started before stop", async () => {
    const store = useConversationsStore()
    const deferred = promiseWithResolvers()
    const live = {
      id: "conversation-one",
      runtime_id: "runtime-one",
      is_live: true,
      status: "running",
    }
    sessionAPI.listOpen.mockReturnValue(deferred.promise)
    const staleFetch = store.fetchAll()

    store.markRuntimeStopped("runtime-one")
    expect(store.liveRows).toEqual([])

    deferred.resolve([live])
    await staleFetch
    expect(store.liveRows).toEqual([])

    sessionAPI.listOpen.mockResolvedValue([
      {
        ...live,
        runtime_id: null,
        is_live: false,
        status: "paused",
      },
    ])
    await store.fetchAll()
    expect(store.liveRows).toEqual([])
  })

  it("shows the same runtime id again when a post-stop refresh reports it live", async () => {
    const store = useConversationsStore()
    const live = {
      id: "conversation-one",
      runtime_id: "runtime-one",
      is_live: true,
      status: "running",
    }
    sessionAPI.listOpen.mockResolvedValue([live])
    await store.fetchAll()

    store.markRuntimeStopped("runtime-one")
    expect(store.liveRows).toEqual([])

    await store.fetchAll()

    expect(store.liveRows).toEqual([expect.objectContaining(live)])
  })

  it("shares one resume while concurrent surface requests target the new runtime id", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const instances = useInstancesStore()
    const deferred = promiseWithResolvers()
    const createSession = vi.spyOn(tabs, "createSession").mockReturnValue(deferred.promise)
    vi.spyOn(instances, "fetchAll").mockResolvedValue()
    sessionAPI.listOpen.mockResolvedValue([])
    const row = {
      id: "saved-one",
      runtime_id: null,
      saved_name: "saved-one",
      config_name: "Pvpn",
      type: "terrarium",
      status: "paused",
      is_live: false,
      node_id: "_host",
    }

    const chat = store.openSurface(row, "chat")
    const inspector = store.openSurface(row, "inspector")

    expect(createSession).toHaveBeenCalledTimes(1)
    expect(store.isResuming("saved-one")).toBe(true)
    expect(createSession).toHaveBeenCalledWith({
      kind: "resume",
      sessionName: "saved-one",
      attachMode: "none",
      onNode: "_host",
    })

    deferred.resolve("runtime-one")
    await Promise.all([chat, inspector])

    expect(store.isResuming("saved-one")).toBe(false)
    expect(tabs.surfaceTabsForTarget("runtime-one").chat).toBeDefined()
    expect(tabs.surfaceTabsForTarget("runtime-one").inspector).toBeDefined()
    expect(tabs.surfaceTabsForTarget("saved-one").chat).toBeUndefined()
  })

  it("continues a team on several machines where each of it was", async () => {
    const store = useConversationsStore()
    const createSession = vi.spyOn(useTabsStore(), "createSession").mockResolvedValue("runtime-one")
    vi.spyOn(useInstancesStore(), "fetchAll").mockResolvedValue()
    sessionAPI.listOpen.mockResolvedValue([
      {
        id: "team",
        saved_name: "at-gpu",
        node_id: "_host",
        parts: [
          { name: "at-gpu", node_id: "gpu" },
          { name: "here", node_id: "" },
        ],
      },
    ])
    await store.fetchAll()

    await store.resume(store.rows[0])

    expect(createSession).toHaveBeenCalledWith(expect.objectContaining({ onNode: "" }))
  })

  it("keeps another conversation resume single-flight while a runtime stops", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const instances = useInstancesStore()
    const deferred = promiseWithResolvers()
    const createSession = vi.spyOn(tabs, "createSession").mockReturnValue(deferred.promise)
    vi.spyOn(instances, "fetchAll").mockResolvedValue()
    sessionAPI.listOpen.mockResolvedValue([])
    const row = {
      id: "saved-one",
      runtime_id: null,
      saved_name: "saved-one",
      status: "paused",
      is_live: false,
      node_id: "_host",
    }
    store.rows = [
      {
        id: "conversation-two",
        runtime_id: "runtime-two",
        status: "running",
        is_live: true,
      },
    ]

    const chat = store.openSurface(row, "chat")
    store.markRuntimeStopped("runtime-two")
    const inspector = store.openSurface(row, "inspector")

    expect(createSession).toHaveBeenCalledTimes(1)
    deferred.resolve("runtime-one")
    await Promise.all([chat, inspector])

    expect(tabs.surfaceTabsForTarget("runtime-one").chat).toBeDefined()
    expect(tabs.surfaceTabsForTarget("runtime-one").inspector).toBeDefined()
  })

  it("keeps another conversation end single-flight while a runtime stops", async () => {
    const store = useConversationsStore()
    const instances = useInstancesStore()
    const deferred = promiseWithResolvers()
    sessionAPI.endConversation.mockReturnValue(deferred.promise)
    vi.spyOn(instances, "fetchAll").mockResolvedValue()
    sessionAPI.listOpen.mockResolvedValue([])
    const row = {
      id: "saved-one",
      conversation_id: "saved-one",
      _hostScope: "_same_origin:__anonymous__",
    }
    store.rows = [
      {
        id: "conversation-two",
        runtime_id: "runtime-two",
        status: "running",
        is_live: true,
      },
    ]

    const first = store.endConversation(row)
    store.markRuntimeStopped("runtime-two")
    const second = store.endConversation(row)

    expect(sessionAPI.endConversation).toHaveBeenCalledTimes(1)
    deferred.resolve({ status: "ended" })
    await Promise.all([first, second])
  })

  it("tells once of a running session why its folder was not changed", async () => {
    const store = useConversationsStore()
    const told = vi.spyOn(ElMessage, "warning").mockImplementation(() => {})
    const words = async (run, code, detail, is_live = true) => {
      told.mockClear()
      const pwd_change_error = { code, detail }
      const row = { id: "talk", runtime_id: run, is_live, pwd_change_error }
      sessionAPI.listOpen.mockResolvedValue([row])
      await store.fetchAll()
      return told.mock.calls.flat()
    }
    expect(await words("one", "pwd_change_failed", "raw", false)).toEqual([])
    const [own, ...more] = await words("one", "pwd_change_failed", "raw")
    expect([own.includes("raw"), more]).toEqual([false, []])
    sessionAPI.listOpen.mockResolvedValue([])
    await store.fetchAll()
    expect(await words("one", "pwd_change_failed", "still raw")).toEqual([])
    // A reason this page has no words for is told as KT said it.
    expect(await words("one", "of_a_newer_KT", "raw")).toEqual(["raw"])
    expect(await words("two", "pwd_change_failed", "raw")).toEqual([own])
    told.mockRestore()
  })

  it("opens a live row directly without resuming it", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const createSession = vi.spyOn(tabs, "createSession")
    const row = {
      id: "saved-one",
      runtime_id: "runtime-one",
      saved_name: "saved-one",
      config_name: "Pvpn",
      type: "terrarium",
      status: "running",
      is_live: true,
    }

    await store.openSurface(row, "chat")

    expect(createSession).not.toHaveBeenCalled()
    expect(tabs.surfaceTabsForTarget("runtime-one").chat).toBeDefined()
  })

  it.each([
    ["history", "chat"],
    ["cancel", "inspector"],
  ])("keeps the rail side-effect free when resume chooses %s", async (_action, surface) => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const instances = useInstancesStore()
    const createSession = vi.spyOn(tabs, "createSession").mockResolvedValue(null)
    const openSurface = vi.spyOn(tabs, "openSurface")
    const fetchInstances = vi.spyOn(instances, "fetchAll")
    const row = {
      id: "saved-one",
      runtime_id: null,
      saved_name: "saved-one",
      config_name: "Pvpn",
      type: "terrarium",
      status: "paused",
      is_live: false,
      node_id: "_host",
    }

    await expect(store.openSurface(row, surface)).resolves.toBeNull()

    expect(createSession).toHaveBeenCalledTimes(1)
    expect(openSurface).not.toHaveBeenCalled()
    expect(fetchInstances).not.toHaveBeenCalled()
    expect(sessionAPI.listOpen).not.toHaveBeenCalled()
    expect(tabs.tabs.some((tab) => tab.id === "attach:null" || tab.id === "inspect:null")).toBe(
      false,
    )
    expect(store.isResuming("saved-one")).toBe(false)
  })

  it("queues one authoritative refresh behind an in-flight fetch", async () => {
    const store = useConversationsStore()
    const initial = promiseWithResolvers()
    const refresh = promiseWithResolvers()
    sessionAPI.listOpen.mockReturnValueOnce(initial.promise).mockReturnValueOnce(refresh.promise)

    const initialFetch = store.fetchAll()
    const refreshOne = store.fetchAll({ force: true })
    const refreshTwo = store.fetchAll({ force: true })
    await flushPromises()

    expect(sessionAPI.listOpen).toHaveBeenCalledTimes(1)

    initial.resolve([{ id: "older", is_live: true, runtime_id: "runtime-older" }])
    await flushPromises()

    expect(sessionAPI.listOpen).toHaveBeenCalledTimes(2)
    expect(store.loading).toBe(true)

    refresh.resolve([{ id: "newer", is_live: true, runtime_id: "runtime-newer" }])
    await Promise.all([initialFetch, refreshOne, refreshTwo])

    expect(store.rows.map((row) => row.id)).toEqual(["newer"])
    expect(store.loading).toBe(false)
  })

  it("reads again when a poll finds an older read of somebody else under way", async () => {
    const store = useConversationsStore()
    const older = promiseWithResolvers()
    sessionAPI.listOpen
      .mockReturnValueOnce(older.promise)
      .mockResolvedValueOnce([{ id: "newer", is_live: true, runtime_id: "newer" }])

    void store.fetchAll()
    store.startPolling()
    older.resolve([{ id: "older", is_live: true, runtime_id: "older" }])
    await flushPromises()
    await flushPromises()
    store.stopPolling()

    expect(store.rows.map((row) => row.id)).toEqual(["newer"])
  })

  it("ignores a poll response after the last subscriber stops", async () => {
    const store = useConversationsStore()
    const request = promiseWithResolvers()
    sessionAPI.listOpen.mockReturnValueOnce(request.promise)

    store.startPolling()
    await flushPromises()
    store.stopPolling()
    request.resolve([{ id: "stale", is_live: true, runtime_id: "runtime-stale" }])
    await flushPromises()

    expect(store.rows).toEqual([])
    expect(store.loading).toBe(false)
  })

  it("ends a dormant row by stable identity without resuming it", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const createSession = vi.spyOn(tabs, "createSession")
    const fetchInstances = vi.spyOn(useInstancesStore(), "fetchAll").mockResolvedValue()
    const row = {
      id: "conversation-one",
      conversation_id: "conversation-one",
      runtime_id: null,
      saved_name: "saved-one",
      is_live: false,
    }

    await store.endConversation(row)

    expect(sessionAPI.endConversation).toHaveBeenCalledWith("conversation-one")
    expect(createSession).not.toHaveBeenCalled()
    expect(fetchInstances).toHaveBeenCalledTimes(1)
    expect(sessionAPI.listOpen).toHaveBeenCalledTimes(1)
  })

  it("uses the authoritative identity when the display id was disambiguated", async () => {
    const store = useConversationsStore()
    sessionAPI.listOpen.mockResolvedValueOnce([
      {
        id: "conversation-one:2",
        conversation_id: "conversation-one",
        saved_name: "saved-one",
      },
    ])

    await store.fetchAll()
    await store.endConversation(store.rows[0])

    expect(sessionAPI.endConversation).toHaveBeenCalledWith("conversation-one")
  })

  it("rejects end while the same conversation is resuming", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const resume = promiseWithResolvers()
    vi.spyOn(tabs, "createSession").mockReturnValueOnce(resume.promise)
    const row = {
      id: "conversation-one",
      conversation_id: "conversation-one",
      saved_name: "saved-one",
      is_live: false,
    }

    const opening = store.openSurface(row, "chat")
    await expect(store.endConversation(row)).rejects.toThrow("still resuming")
    resume.resolve("runtime-one")
    await opening

    expect(sessionAPI.endConversation).not.toHaveBeenCalled()
  })

  it("invalidates an in-flight fetch when the same-origin user changes", async () => {
    const store = useConversationsStore()
    const auth = useAuthStore()
    const pending = promiseWithResolvers()
    sessionAPI.listOpen.mockReturnValueOnce(pending.promise).mockResolvedValueOnce([])

    store.startPolling()
    await Promise.resolve()
    auth.sameOriginUser = { id: "user-two" }
    await Promise.resolve()
    pending.resolve([
      {
        id: "stale",
        conversation_id: "stale",
        saved_name: "stale",
        session_type: "agent",
        is_live: false,
      },
    ])
    await Promise.resolve()
    await Promise.resolve()

    expect(sessionAPI.listOpen).toHaveBeenCalledTimes(2)
    expect(store.rows).toEqual([])
    store.stopPolling()
  })

  it("rejects every waiter for a shared resume after the host scope changes", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const hosts = useHostsStore()
    const resume = promiseWithResolvers()
    vi.spyOn(tabs, "createSession").mockReturnValueOnce(resume.promise)
    const row = {
      id: "conversation-one",
      conversation_id: "conversation-one",
      saved_name: "saved-one",
      is_live: false,
    }

    const chat = store.openSurface(row, "chat")
    const inspector = store.openSurface(row, "inspector")
    hosts.activeHostId = "other-host"
    resume.resolve("runtime-old-host")

    const results = await Promise.allSettled([chat, inspector])
    expect(results.map((result) => result.status)).toEqual(["rejected", "rejected"])
    expect(results.map((result) => result.reason?.message)).toEqual([
      expect.stringContaining("host changed"),
      expect.stringContaining("host changed"),
    ])
    expect(tabs.surfaceTabsForTarget("runtime-old-host").chat).toBeUndefined()
    expect(tabs.surfaceTabsForTarget("runtime-old-host").inspector).toBeUndefined()
  })

  it("rejects a completed end after the host scope changes", async () => {
    const store = useConversationsStore()
    const hosts = useHostsStore()
    const instances = useInstancesStore()
    const end = promiseWithResolvers()
    sessionAPI.endConversation.mockReturnValueOnce(end.promise)
    const fetchInstances = vi.spyOn(instances, "fetchAll").mockResolvedValue()
    const row = {
      id: "conversation-one",
      conversation_id: "conversation-one",
      saved_name: "saved-one",
      is_live: false,
    }

    const ending = store.endConversation(row)
    hosts.activeHostId = "other-host"
    end.resolve({ status: "ended" })

    await expect(ending).rejects.toThrow("host changed")
    expect(fetchInstances).not.toHaveBeenCalled()
  })

  it("rejects a row from the previous host before issuing an action", async () => {
    const store = useConversationsStore()
    const tabs = useTabsStore()
    const hosts = useHostsStore()
    hosts.activeHostId = "host-one"
    sessionAPI.listOpen.mockResolvedValueOnce([
      {
        id: "conversation-one",
        conversation_id: "conversation-one",
        saved_name: "saved-one",
        is_live: false,
        node_id: "_host",
      },
    ])
    const createSession = vi.spyOn(tabs, "createSession").mockResolvedValue("runtime-one")

    await store.fetchAll()
    const staleRow = store.rows[0]
    hosts.activeHostId = "host-two"

    await expect(store.openSurface(staleRow, "chat")).rejects.toThrow("different host")
    await expect(store.endConversation(staleRow)).rejects.toThrow("different host")
    expect(createSession).not.toHaveBeenCalled()
    expect(sessionAPI.endConversation).not.toHaveBeenCalled()
  })

  it("keeps a row retryable when ending fails", async () => {
    const store = useConversationsStore()
    const row = { id: "conversation-one", runtime_id: null }
    sessionAPI.endConversation
      .mockRejectedValueOnce(new Error("end failed"))
      .mockResolvedValueOnce({ status: "ended" })

    await expect(store.endConversation(row)).rejects.toThrow("end failed")
    await store.endConversation(row)

    expect(sessionAPI.endConversation).toHaveBeenCalledTimes(2)
  })
})

function promiseWithResolvers() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

async function flushPromises() {
  await Promise.resolve()
  await Promise.resolve()
}
