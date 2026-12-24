import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const intervalCtl = { start: vi.fn(), stop: vi.fn(), isRunning: vi.fn(() => true) }

vi.mock("@/platform/time/useVisibilityInterval", () => ({
  createVisibilityInterval: vi.fn(() => intervalCtl),
}))

vi.mock("@/platform/api/api", () => ({
  nodesAPI: {
    list: vi.fn(),
    labStatus: vi.fn(async () => ({ mode: "lab-host" })),
    status: vi.fn(),
    deployCreature: vi.fn(),
  },
}))

import { nodesAPI } from "@/platform/api/api"
import { useClusterStore } from "./cluster"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  intervalCtl.start.mockClear()
  intervalCtl.stop.mockClear()
})

afterEach(() => {
  // each test resets the store explicitly via reset()
})

describe("cluster store — hydrate", () => {
  it("asks a server that takes no other machines for none", async () => {
    nodesAPI.labStatus.mockResolvedValueOnce({ mode: "standalone" })
    const store = useClusterStore()
    await store.hydrate()
    expect(store.mode).toBe("standalone")
    expect(store.sites).toEqual([])
    expect(store.isCluster).toBe(false)
    expect(nodesAPI.list).not.toHaveBeenCalled()
  })

  it("lab-host (200 on /api/nodes) → fetches and normalizes site list", async () => {
    nodesAPI.list.mockResolvedValueOnce({
      nodes: [
        { node_id: "_host", is_host: true, status: "online", creatures: 3 },
        { node_id: "worker-1", is_host: false, status: "online", creatures: 1 },
      ],
    })
    const store = useClusterStore()
    await store.hydrate()
    expect(store.mode).toBe("lab-host")
    expect(store.isCluster).toBe(true)
    expect(store.siteCount).toBe(2)
    expect(store.showPickers).toBe(true)
    expect(store.sites[0]).toEqual({
      nodeId: "_host",
      isHost: true,
      status: "online",
      creatures: 3,
    })
    expect(store.sites[1].nodeId).toBe("worker-1")
  })

  it("lab-host with only one site → showPickers is false", async () => {
    nodesAPI.list.mockResolvedValueOnce({
      nodes: [{ node_id: "_host", is_host: true, status: "online", creatures: 0 }],
    })
    const store = useClusterStore()
    await store.hydrate()
    expect(store.isCluster).toBe(true)
    expect(store.siteCount).toBe(1)
    expect(store.showPickers).toBe(false)
  })

  it("5xx failure → mode unchanged, error recorded, sites kept", async () => {
    // First hydrate succeeds — populates state.
    nodesAPI.list.mockResolvedValueOnce({
      nodes: [{ node_id: "_host", is_host: true, status: "online", creatures: 1 }],
    })
    const store = useClusterStore()
    await store.hydrate()
    expect(store.mode).toBe("lab-host")
    // Second hydrate fails with 503 — sites stay populated.
    const err = new Error("503")
    err.response = { status: 503 }
    nodesAPI.list.mockRejectedValueOnce(err)
    await store.hydrate()
    expect(store.mode).toBe("lab-host")
    expect(store.sites).toHaveLength(1)
    expect(store.error).toBe("503")
  })
})

describe("cluster store — markSiteOffline", () => {
  it("immediately marks the matching site unreachable", async () => {
    nodesAPI.list
      .mockResolvedValueOnce({
        nodes: [
          { node_id: "_host", is_host: true, status: "online", creatures: 1 },
          { node_id: "worker-1", is_host: false, status: "online", creatures: 1 },
        ],
      })
      // Second hydrate (triggered by markSiteOffline) sees the worker
      // already gone — still in unreachable status.
      .mockResolvedValueOnce({
        nodes: [
          { node_id: "_host", is_host: true, status: "online", creatures: 1 },
          { node_id: "worker-1", is_host: false, status: "unreachable", creatures: null },
        ],
      })
    const store = useClusterStore()
    await store.hydrate()
    expect(store.getSite("worker-1").status).toBe("online")
    await store.markSiteOffline("worker-1")
    expect(store.getSite("worker-1").status).toBe("unreachable")
  })
})

describe("cluster store — polling", () => {
  it("reset stops polling and clears state", async () => {
    nodesAPI.list.mockResolvedValueOnce({
      nodes: [
        { node_id: "_host", is_host: true, status: "online", creatures: 1 },
        { node_id: "worker-1", is_host: false, status: "online", creatures: 1 },
      ],
    })
    const store = useClusterStore()
    await store.hydrate()
    store.startPolling()
    store.reset()
    expect(store.mode).toBe("standalone")
    expect(store.sites).toEqual([])
    expect(intervalCtl.stop).toHaveBeenCalled()
  })
})
