import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { useClusterStore } from "@/state/machines/cluster.js"
import { useNotificationsStore } from "@/state/attention/notifications.js"

let storage
beforeEach(() => {
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
    clear: () => storage.clear(),
    get length() {
      return storage.size
    },
    key: (i) => Array.from(storage.keys())[i] ?? null,
  })
  setActivePinia(createPinia())
})

describe("chat store — Phase B UI event dispatch", () => {
  it("appends a ui_event message when a confirm event arrives", () => {
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "confirm",
      source: "main",
      event_id: "ev_1",
      interactive: true,
      surface: "modal",
      payload: {
        prompt: "Allow bash?",
        options: [
          { id: "allow", label: "Allow", style: "primary" },
          { id: "deny", label: "Deny", style: "danger" },
        ],
      },
    })

    expect(chat.messagesByTab.main.length).toBe(1)
    const msg = chat.messagesByTab.main[0]
    expect(msg.role).toBe("ui_event")
    expect(msg.uiEventType).toBe("confirm")
    expect(msg.eventId).toBe("ev_1")
    expect(msg.interactive).toBe(true)
    expect(msg.replied).toBe(false)
    expect(msg.payload.options.length).toBe(2)
  })

  it("mutates an existing progress message when update_target matches", () => {
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "progress",
      source: "main",
      event_id: "bar_1",
      payload: { label: "indexing", value: 0, max: 100 },
    })
    chat._onMessage({
      type: "progress",
      source: "main",
      update_target: "bar_1",
      payload: { value: 50 },
    })

    const list = chat.messagesByTab.main
    expect(list.length).toBe(1)
    expect(list[0].payload.value).toBe(50)
    expect(list[0].payload.max).toBe(100)
    expect(list[0].payload.label).toBe("indexing")
  })

  it("wire_inbound carries crossNode=true when activity has cross_node flag", () => {
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "activity",
      source: "main",
      activity_type: "wire_inbound",
      from: "alice",
      to: "main",
      content_preview: "hello",
      with_content: true,
      turn_index: 1,
      cross_node: true,
    })

    const list = chat.messagesByTab.main
    expect(list.length).toBe(1)
    expect(list[0].role).toBe("wire_inbound")
    expect(list[0].crossNode).toBe(true)
    expect(list[0].from).toBe("alice")
  })

  it("wire_inbound reads the sender turn from source_turn_index, not turn_index", () => {
    // turn_index/branch_id on a frame are receiver-timeline stamps; the
    // sender's turn arrives under source_turn_index.
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "activity",
      source: "main",
      activity_type: "wire_inbound",
      from: "alice",
      to: "main",
      content_preview: "hello",
      with_content: true,
      source_turn_index: 7,
    })

    expect(chat.messagesByTab.main[0].turnIndex).toBe(7)
  })

  it("frames tagged with the root creature's real name land on the root tab", () => {
    // Recipe terrariums key the privileged creature's tab "root" while
    // every backend frame carries its real name; without the alias every
    // lookup misses and the frame is dropped.
    const chat = useChatStore()
    chat.messagesByTab = { root: [] }
    chat.tabs = ["root"]
    chat._rootSourceName = "orchestrator"

    chat._onMessage({
      type: "activity",
      source: "orchestrator",
      activity_type: "wire_inbound",
      from: "scout",
      to: "orchestrator",
      content_preview: "report",
      with_content: true,
      source_turn_index: 2,
    })
    chat._onMessage({ type: "text", source: "orchestrator", content: "hi" })

    const list = chat.messagesByTab.root
    expect(list.length).toBe(2)
    expect(list[0].role).toBe("wire_inbound")
    expect(list[0].from).toBe("scout")
    expect(list[1].role).toBe("assistant")
    expect(chat.processingByTab.root).toBe(true)
  })

  it("real-name frames keep their own tab when it exists", () => {
    const chat = useChatStore()
    chat.messagesByTab = { root: [], orchestrator: [] }
    chat.tabs = ["root", "orchestrator"]
    chat._rootSourceName = "orchestrator"

    chat._onMessage({ type: "text", source: "orchestrator", content: "hi" })

    expect(chat.messagesByTab.orchestrator.length).toBe(1)
    expect(chat.messagesByTab.root.length).toBe(0)
  })

  it("_notifyWorkerDisconnect fires toast + markSiteOffline for worker session", () => {
    const chat = useChatStore()
    chat.sessionInfo = { ...chat.sessionInfo, homeNode: "worker-1" }
    const cluster = useClusterStore()
    cluster.$patch({
      mode: "lab-host",
      sites: [{ nodeId: "worker-1", isHost: false, status: "online", creatures: 1 }],
    })
    const notifs = useNotificationsStore()
    chat._notifyWorkerDisconnect()
    expect(cluster.getSite("worker-1").status).toBe("unreachable")
    expect(notifs.history.length).toBeGreaterThan(0)
    expect(notifs.history[0].level).toBe("warn")
  })

  it("marks an event superseded on ui_supersede", () => {
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "confirm",
      source: "main",
      event_id: "ev_2",
      interactive: true,
      payload: { prompt: "x", options: [{ id: "ok", label: "OK" }] },
    })
    chat._onMessage({
      type: "ui_supersede",
      source: "main",
      event_id: "ev_2",
    })

    const msg = chat.messagesByTab.main[0]
    expect(msg.superseded).toBe(true)
    expect(msg.replied).toBe(false)
  })

  it("submitUIReply marks the message replied and queues a ui_reply frame", () => {
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "ask_text",
      source: "main",
      event_id: "ev_3",
      interactive: true,
      payload: { prompt: "Name?" },
    })

    const sent = []
    const send = vi.fn((data) => sent.push(JSON.parse(data)))
    // Without a line the question stays open.
    chat._ws = { readyState: WebSocket.CLOSED, send }
    expect(chat.submitUIReply("main", "ev_3", "submit", { text: "alice" })).toBe(false)
    expect(chat.messagesByTab.main[0].replied).toBe(false)
    expect(sent).toEqual([])

    chat._ws = { readyState: WebSocket.OPEN, send }
    expect(chat.submitUIReply("main", "ev_3", "submit", { text: "alice" })).toBe(true)

    const msg = chat.messagesByTab.main[0]
    expect(msg.replied).toBe(true)
    expect(msg.repliedActionId).toBe("submit")
    expect(msg.repliedValues).toEqual({ text: "alice" })
    expect(sent).toMatchObject([
      { type: "ui_reply", target: "main", event_id: "ev_3", action_id: "submit" },
    ])
    expect(sent[0].values).toEqual({ text: "alice" })
  })

  it("ui_reply_ack with status=superseded flips the message superseded", () => {
    const chat = useChatStore()
    chat.messagesByTab = { main: [] }
    chat.tabs = ["main"]

    chat._onMessage({
      type: "confirm",
      source: "main",
      event_id: "ev_4",
      interactive: true,
      payload: { prompt: "x", options: [{ id: "ok", label: "OK" }] },
    })
    chat._onMessage({
      type: "ui_reply_ack",
      source: "main",
      event_id: "ev_4",
      status: "superseded",
    })

    const msg = chat.messagesByTab.main[0]
    expect(msg.superseded).toBe(true)
  })
})
