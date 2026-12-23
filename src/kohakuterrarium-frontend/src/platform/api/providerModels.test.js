import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  PROVIDER_MODELS_TTL_MS,
  _resetProviderModelsForTests,
  bindProviderPresets,
  invalidateProviderModels,
  isProviderModelsStale,
  loadProviderModels,
  providerModelsEntry,
} from "./providerModels"

function deferred() {
  let resolve, reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function catalogApi(scope = "") {
  const pending = []
  return {
    pending,
    discoveryScope: () => scope,
    discoverModels: vi.fn(() => {
      const next = deferred()
      pending.push(next)
      return next.promise
    }),
  }
}

const rows = (...ids) => ids.map((id) => ({ id, name: id }))

// Drain the microtask queue enough for a flight (then → finally → chained
// then) and any revalidation it arms to run.
const drain = async () => {
  for (let i = 0; i < 8; i++) await Promise.resolve()
}

beforeEach(() => {
  _resetProviderModelsForTests()
  vi.useFakeTimers()
  vi.setSystemTime(new Date("2026-11-26T10:00:00Z"))
})

afterEach(() => {
  vi.useRealTimers()
})

describe("provider models cache", () => {
  it("serves cached rows instantly and refetches in the background after the TTL", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    const entry = providerModelsEntry(api, "qwen")
    expect(entry.loading.value).toBe(true)
    expect(entry.hasLoaded.value).toBe(false)
    api.pending[0].resolve({ models: rows("a"), fetched_at: "2026-11-26T09:59:00+00:00" })
    expect(await first).toEqual(rows("a"))
    expect(entry.fetchedAt.value).toBe("2026-11-26T09:59:00+00:00")
    expect(entry.loading.value).toBe(false)

    vi.advanceTimersByTime(PROVIDER_MODELS_TTL_MS - 1)
    expect(await loadProviderModels(api, "qwen")).toEqual(rows("a"))
    expect(api.discoverModels).toHaveBeenCalledTimes(1)

    vi.advanceTimersByTime(1)
    expect(isProviderModelsStale(entry)).toBe(true)
    const background = loadProviderModels(api, "qwen")
    expect(api.discoverModels.mock.calls).toEqual([["qwen"], ["qwen"]])
    expect(entry.rows.value).toEqual(rows("a"))
    expect(entry.loading.value).toBe(true)
    api.pending[1].resolve({ models: rows("b") })
    expect(await background).toEqual(rows("b"))
    expect(entry.rows.value).toEqual(rows("b"))
  })

  it("forces a refetch with refresh=true even when fresh", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].resolve({ models: rows("a") })
    await first
    const forced = loadProviderModels(api, "qwen", { refresh: true })
    expect(api.discoverModels.mock.calls).toEqual([["qwen"], ["qwen", { refresh: true }]])
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("a"))
    api.pending[1].resolve({ models: rows("c") })
    expect(await forced).toEqual(rows("c"))
  })

  it("de-duplicates in-flight requests per provider and lets refresh supersede a plain load", async () => {
    const api = catalogApi()
    const one = loadProviderModels(api, "qwen")
    const two = loadProviderModels(api, "qwen")
    const other = loadProviderModels(api, "mimo")
    expect(one).toBe(two)
    expect(api.discoverModels).toHaveBeenCalledTimes(2)

    const forced = loadProviderModels(api, "qwen", { refresh: true })
    expect(loadProviderModels(api, "qwen", { refresh: true })).toBe(forced)
    expect(loadProviderModels(api, "qwen")).toBe(forced)
    expect(api.discoverModels).toHaveBeenCalledTimes(3)
    api.pending[2].resolve({ models: rows("forced") })
    api.pending[0].resolve({ models: rows("superseded") })
    api.pending[1].resolve({ models: rows("m") })
    await Promise.all([one, forced, other])
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("forced"))
    expect(providerModelsEntry(api, "mimo").rows.value).toEqual(rows("m"))
  })

  it("keeps the previous rows when a refresh fails and clears the error on success", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].resolve({ models: rows("a") })
    await first
    const failing = loadProviderModels(api, "qwen", { refresh: true })
    api.pending[1].reject({ response: { data: { detail: "Provider is offline" } } })
    expect(await failing).toEqual(rows("a"))
    const entry = providerModelsEntry(api, "qwen")
    expect(entry.rows.value).toEqual(rows("a"))
    expect(entry.failed.value).toBe(true)
    expect(entry.errorDetail.value).toBe("Provider is offline")
    expect(entry.loading.value).toBe(false)

    const retry = loadProviderModels(api, "qwen", { refresh: true })
    api.pending[2].resolve({ models: rows("b") })
    await retry
    expect(entry.failed.value).toBe(false)
    expect(entry.errorDetail.value).toBe("")
  })

  it("retries a first load that failed and reports a synchronous throw", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].reject(new Error("network"))
    expect(await first).toEqual([])
    const entry = providerModelsEntry(api, "qwen")
    expect(entry.failed.value).toBe(true)
    expect(entry.errorDetail.value).toBe("")
    const second = loadProviderModels(api, "qwen")
    expect(api.discoverModels).toHaveBeenCalledTimes(2)
    api.pending[1].resolve({ models: rows("ok") })
    expect(await second).toEqual(rows("ok"))

    const broken = {
      discoverModels: () => {
        throw new Error("boom")
      },
    }
    expect(await loadProviderModels(broken, "qwen")).toEqual([])
    expect(providerModelsEntry(broken, "qwen").failed.value).toBe(true)
  })

  it("invalidates one provider or all, and keeps hosts and API objects apart", async () => {
    const api = catalogApi()
    const loaded = [loadProviderModels(api, "qwen"), loadProviderModels(api, "mimo")]
    api.pending[0].resolve({ models: rows("q") })
    api.pending[1].resolve({ models: rows("m") })
    await Promise.all(loaded)
    const qwen = providerModelsEntry(api, "qwen")
    const mimo = providerModelsEntry(api, "mimo")

    invalidateProviderModels("qwen")
    const fresh = providerModelsEntry(api, "qwen")
    expect(fresh).not.toBe(qwen)
    expect(fresh.rows.value).toEqual([])
    expect(providerModelsEntry(api, "mimo")).toBe(mimo)
    invalidateProviderModels()
    expect(providerModelsEntry(api, "mimo")).not.toBe(mimo)

    expect(providerModelsEntry(catalogApi(), "mimo")).not.toBe(providerModelsEntry(api, "mimo"))
    let scope = "host-a"
    const hosted = { discoverModels: api.discoverModels, discoveryScope: () => scope }
    const onA = providerModelsEntry(hosted, "qwen")
    scope = "host-b"
    expect(providerModelsEntry(hosted, "qwen")).not.toBe(onA)
    scope = "host-a"
    expect(providerModelsEntry(hosted, "qwen")).toBe(onA)
    const throwing = {
      discoveryScope: () => {
        throw new Error("no pinia")
      },
    }
    expect(providerModelsEntry(throwing, "qwen")).toBe(providerModelsEntry(throwing, "qwen"))
  })

  it("treats a clock that moved backwards as stale", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].resolve({ models: "not a list" })
    expect(await first).toEqual([])
    vi.setSystemTime(new Date("2026-11-26T09:00:00Z"))
    expect(isProviderModelsStale(providerModelsEntry(api, "qwen"))).toBe(true)
  })

  it("shows stale rows immediately, revalidates in the background and swaps them in", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    const entry = providerModelsEntry(api, "qwen")
    api.pending[0].resolve({ models: rows("cached"), stale: true, fetched_at: "old" })
    await drain()
    // The stale rows are already in the entry, and busy (loading without rows)
    // is false because the load has landed.
    expect(entry.rows.value).toEqual(rows("cached"))
    expect(entry.hasLoaded.value).toBe(true)
    expect(entry.fetchedAt.value).toBe("old")
    // An automatic revalidation started at once — never a user refresh, which
    // the backend treats as manual and may recheck models.dev for.
    expect(api.discoverModels.mock.calls).toEqual([["qwen"], ["qwen", { revalidate: true }]])
    api.pending[1].resolve({ models: rows("fresh") })
    expect(await first).toEqual(rows("fresh"))
    expect(entry.rows.value).toEqual(rows("fresh"))
    // The revalidated response is not stale, so no further load is armed.
    expect(api.discoverModels).toHaveBeenCalledTimes(2)
  })

  it("keeps the stale rows when the automatic revalidation fails", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    const entry = providerModelsEntry(api, "qwen")
    api.pending[0].resolve({ models: rows("cached"), stale: true })
    // Let the stale rows land and the revalidation call start.
    await drain()
    api.pending[1].reject({ response: { data: { detail: "offline" } } })
    expect(await first).toEqual(rows("cached"))
    // Rows stay, and the entry is not failed while rows exist: no blank list,
    // no blocking error.
    expect(entry.rows.value).toEqual(rows("cached"))
    expect(entry.failed.value).toBe(false)
    expect(entry.errorDetail.value).toBe("")
    expect(entry.loading.value).toBe(false)
    // The next plain load reuses the fresh TTL window without another request.
    expect(await loadProviderModels(api, "qwen")).toEqual(rows("cached"))
    expect(api.discoverModels).toHaveBeenCalledTimes(2)
  })

  it("treats a stale response after an epoch change as superseded", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    invalidateProviderModels("qwen")
    api.pending[0].resolve({ models: rows("cached"), stale: true })
    // The response raced an invalidation, so it lands in the orphaned entry
    // while the live entry stays empty until its own load resolves.
    await drain()
    const entry = providerModelsEntry(api, "qwen")
    expect(entry.rows.value).toEqual([])
    expect(entry.hasLoaded.value).toBe(false)
    // The revalidation flight feeds the live entry, not the orphan.
    api.pending[1].resolve({ models: rows("fresh") })
    await drain()
    expect(entry.rows.value).toEqual(rows("fresh"))
  })

  it("does not arm a revalidation without the stale flag", async () => {
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].resolve({ models: rows("a") })
    expect(await first).toEqual(rows("a"))
    expect(api.discoverModels).toHaveBeenCalledTimes(1)
    // Fresh response: no background refresh.
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("a"))
  })

  it("shows stale rows without a prior cache and keeps single-flight revalidation", async () => {
    // First ever load (e.g. after a KT restart): the backend still answers the
    // non-refresh call from its disk cache with the stale flag.
    const api = catalogApi()
    const one = loadProviderModels(api, "qwen")
    const two = loadProviderModels(api, "qwen")
    expect(one).toBe(two)
    api.pending[0].resolve({ models: rows("cached"), stale: true })
    await drain()
    // One plain call plus one revalidating load, shared.
    expect(api.discoverModels.mock.calls).toEqual([["qwen"], ["qwen", { revalidate: true }]])
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("cached"))
    api.pending[1].resolve({ models: rows("fresh") })
    await one
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("fresh"))
  })

  it("a user refresh during a revalidation sends its own refresh: true", async () => {
    // The revalidation is in flight (pending[1]); a manual refresh must NOT
    // join it on the frontend. It sends its own refresh: true request — the
    // backend joins the in-flight fetch and also performs the manual
    // models.dev registry recheck that only a user request may trigger.
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].resolve({ models: rows("cached"), stale: true })
    await drain()
    const manual = loadProviderModels(api, "qwen", { refresh: true })
    expect(api.discoverModels.mock.calls).toEqual([
      ["qwen"],
      ["qwen", { revalidate: true }],
      ["qwen", { refresh: true }],
    ])
    // The refresh supersedes the revalidation: resolving it alone is enough.
    api.pending[2].resolve({ models: rows("fresh") })
    expect(await manual).toEqual(rows("fresh"))
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("fresh"))
    // The superseded revalidation's late write is discarded.
    api.pending[1].resolve({ models: rows("too-late") })
    await drain()
    expect(providerModelsEntry(api, "qwen").rows.value).toEqual(rows("fresh"))
  })

  it("still sends refresh for the manual refresh path", async () => {
    // The refresh button reaches the backend with ?refresh=true exactly as
    // before the revalidate parameter existed.
    const api = catalogApi()
    const first = loadProviderModels(api, "qwen")
    api.pending[0].resolve({ models: rows("a") })
    await first
    const manual = loadProviderModels(api, "qwen", { refresh: true })
    api.pending[1].resolve({ models: rows("a") })
    await manual
    expect(api.discoverModels.mock.calls).toEqual([["qwen"], ["qwen", { refresh: true }]])
  })
})

describe("bindProviderPresets latest_preset", () => {
  const latest = (extra = {}) => ({
    name: "kept",
    model: "m",
    provider: "qwen",
    max_context: 2000000,
    ...extra,
  })
  const row = (extra = {}) => ({
    id: "m",
    name: "Model",
    has_preset: true,
    preset: { name: "kept", model: "m", provider: "qwen", max_context: 1000 },
    latest_preset: latest(),
    ...extra,
  })
  const saved = (extra = {}) => ({
    name: "kept",
    model: "m",
    provider: "qwen",
    source: "user",
    ...extra,
  })

  it("keeps latest_preset when the bound saved preset matches it", () => {
    const bound = bindProviderPresets([row()], [saved()], "qwen", true)
    expect(bound[0].latest_preset).toEqual(latest())
    expect(bound[0].preset.name).toBe("kept")
  })

  it("drops latest_preset when the bound saved preset is missing or stale", () => {
    // Stale branch: discovery knew a preset the saved inventory no longer has.
    const bound = bindProviderPresets([row()], [], "qwen", true)
    expect(bound[0].stalePreset).toBe(true)
    expect(bound[0].latest_preset).toBeUndefined()
    // Before the saved inventory loads the row is untouched and still shows it.
    const unloaded = bindProviderPresets([row()], [], "qwen", false)
    expect(unloaded[0].latest_preset).toEqual(latest())
  })

  it("drops latest_preset when the bound preset's name differs from the latest one", () => {
    // A user preset aliased to the same model takes binding priority and
    // renames the row; the latest payload no longer describes it.
    const other = bindProviderPresets([row()], [saved({ name: "renamed" })], "qwen", true)
    expect(other[0].preset.name).toBe("renamed")
    expect(other[0].latest_preset).toBeUndefined()
    // Same-name path: draft binding where the bound preset name mismatches.
    const renamed = bindProviderPresets(
      [row({ preset: { name: "other", model: "m", provider: "qwen", source: "draft" } })],
      [{ name: "other", model: "m", provider: "qwen", source: "draft" }],
      "qwen",
      false,
    )
    expect(renamed[0].preset.name).toBe("other")
    expect(renamed[0].latest_preset).toBeUndefined()
  })

  it("drops latest_preset when a same-name override points at a different model", () => {
    // The preset under the latest name now models a different row's model.
    const bound = bindProviderPresets(
      [row(), { id: "elsewhere", name: "Other", has_preset: false }],
      [saved({ model: "elsewhere" })],
      "qwen",
      true,
    )
    expect(bound[1].preset.model).toBe("elsewhere")
    expect(bound[1].latest_preset).toBeUndefined()
    expect(bound[0].stalePreset).toBe(true)
  })

  it("never carries latest_preset for multi-alias rows", () => {
    const bound = bindProviderPresets([row()], [saved(), saved({ name: "second" })], "qwen", true)
    expect(bound[0].preset_choices).toEqual(["kept", "second"])
    expect(bound[0].latest_preset).toBeUndefined()
  })
})
