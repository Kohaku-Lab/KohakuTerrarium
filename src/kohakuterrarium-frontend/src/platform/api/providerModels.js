import { ref, shallowRef } from "vue"

import { tablesAge } from "@/platform/ws/serverChanges/tables"

// Shared stale-while-revalidate cache of provider model catalogs, used by the
// model switcher and the Settings discovery picker. Host-neutral: entries are
// keyed by the catalog API object, its optional `discoveryScope()`, and the
// provider name.
export const PROVIDER_MODELS_TTL_MS = 10 * 60_000

let caches = new WeakMap()
let globalEpoch = 0
const providerEpochs = new Map()

function epochOf(provider) {
  return `${globalEpoch}:${providerEpochs.get(provider) || 0}`
}

function scopeOf(api) {
  try {
    return api?.discoveryScope?.() || ""
  } catch {
    return ""
  }
}

function createEntry(epoch) {
  return {
    epoch,
    rows: shallowRef([]),
    fetchedAt: ref(""),
    listedBy: ref(""),
    hasLoaded: ref(false),
    loading: ref(false),
    failed: ref(false),
    errorDetail: ref(""),
    loadedAt: 0,
    // The age of the server's tables at the last answer, and at the request on its way.
    age: -1,
    askedAge: -1,
    inFlight: null,
    forced: false,
    revalidating: false,
    request: 0,
  }
}

/** The live cache entry for one provider of `api`; replaced after invalidation. */
export function providerModelsEntry(api, provider) {
  let entries = caches.get(api)
  if (!entries) {
    entries = new Map()
    caches.set(api, entries)
  }
  const key = `${scopeOf(api)}\u0000${provider}`
  const epoch = epochOf(provider)
  let entry = entries.get(key)
  if (!entry || entry.epoch !== epoch) {
    entry = createEntry(epoch)
    entries.set(key, entry)
  }
  return entry
}

export function isProviderModelsStale(entry, now = Date.now()) {
  if (!entry.hasLoaded.value || entry.age !== tablesAge.value) return true
  const age = now - entry.loadedAt
  return age < 0 || age >= PROVIDER_MODELS_TTL_MS
}

/**
 * Fetch `provider`'s catalog into its entry when missing or older than the TTL
 * or than the server's tables, or always with `refresh`. Concurrent calls share one request; a failure keeps
 * the previous rows and marks the entry failed. Resolves to the entry's rows.
 *
 * A non-refresh response flagged `stale: true` carries the backend's last
 * cached catalog: those rows are stored (and stay visible, `busy` is false
 * because `hasLoaded` is true) and a background revalidation starts at once,
 * swapping in fresh rows when it lands. A failed revalidation keeps the stale
 * rows without failing the entry; revalidated responses never re-arm.
 *
 * `revalidate` is the automatic counterpart of `refresh`: it never triggers a
 * manual models.dev registry recheck, it just waits for the backend's own
 * background refresh. A user refresh arriving while a revalidation is in
 * flight supersedes it with its own `refresh: true` request; the backend
 * joins the in-flight fetch and also performs the manual registry recheck.
 */
export function loadProviderModels(api, provider, { refresh = false } = {}) {
  const entry = providerModelsEntry(api, provider)
  const comes = entry.inFlight && entry.askedAge === tablesAge.value
  if (comes && (!refresh || entry.forced)) return entry.inFlight
  if (!refresh && !isProviderModelsStale(entry)) return Promise.resolve(entry.rows.value)
  // A list somebody asked for anew stays asked for anew.
  return startFlight(api, provider, entry, refresh || Boolean(entry.inFlight && entry.forced))
}

/**
 * One shared fetch into `entry`. `refresh` forces fresh data (user-initiated);
 * a plain load may be answered from the backend's cache. Neither ever re-arms.
 */
function startFlight(api, provider, entry, refresh) {
  const request = ++entry.request
  const age = (entry.askedAge = tablesAge.value)
  entry.forced = refresh
  entry.loading.value = true
  let call
  try {
    call = refresh ? api.discoverModels(provider, { refresh: true }) : api.discoverModels(provider)
  } catch (cause) {
    call = Promise.reject(cause)
  }
  const flight = Promise.resolve(call)
    .then(
      (data) => {
        if (request !== entry.request) return entry.rows.value
        const wasStaleResponse = !refresh && data?.stale === true
        entry.rows.value = Array.isArray(data?.models) ? data.models : []
        entry.fetchedAt.value = data?.fetched_at || ""
        entry.listedBy.value = data?.listed_by || ""
        entry.loadedAt = Date.now()
        entry.age = age
        entry.hasLoaded.value = true
        entry.failed.value = false
        entry.errorDetail.value = ""
        if (wasStaleResponse) {
          // The backend served the last cached catalog; revalidate right away.
          // Rows stay visible (busy is false because hasLoaded is true), and the
          // revalidation below reuses the single-flight logic.
          return { stale: true, rows: entry.rows.value }
        }
        return entry.rows.value
      },
      (cause) => {
        if (request === entry.request) {
          entry.failed.value = true
          entry.errorDetail.value = cause?.response?.data?.detail || ""
        }
        return entry.rows.value
      },
    )
    .finally(() => {
      if (request !== entry.request) return
      entry.loading.value = false
      entry.inFlight = null
      entry.forced = false
    })
  // Stale-while-revalidate: the backend just served its cached catalog, so an
  // automatic revalidation starts immediately and swaps the rows in when it
  // lands. It never uses `refresh`, which the backend reserves for
  // user-initiated requests that may recheck models.dev. A failing
  // revalidation keeps the stale rows and leaves the entry unfailed while rows
  // exist, so the list never blanks nor shows a blocking error.
  const chained = flight.then((result) => {
    if (!result?.stale || request !== entry.request) return result?.rows || result
    return revalidateProviderModels(api, provider).then((refreshed) => {
      if (entry.rows.value.length) {
        entry.failed.value = false
        entry.errorDetail.value = ""
      }
      return refreshed
    })
  })
  entry.inFlight = chained
  return chained
}

/**
 * Automatic revalidation: wait for the backend's background refresh, no
 * registry recheck. A manual refresh during it supersedes it: the new flight
 * bumps `entry.request`, so the revalidation's late write is discarded, and
 * the manual `refresh: true` request carries the manual registry recheck.
 */
function revalidateProviderModels(api, provider) {
  const entry = providerModelsEntry(api, provider)
  if (entry.inFlight && !entry.forced) return entry.inFlight
  const request = ++entry.request
  const age = (entry.askedAge = tablesAge.value)
  entry.loading.value = true
  let call
  try {
    call = api.discoverModels(provider, { revalidate: true })
  } catch (cause) {
    call = Promise.reject(cause)
  }
  const flight = Promise.resolve(call)
    .then(
      (data) => {
        if (request !== entry.request) return entry.rows.value
        entry.rows.value = Array.isArray(data?.models) ? data.models : []
        entry.fetchedAt.value = data?.fetched_at || ""
        entry.listedBy.value = data?.listed_by || ""
        entry.loadedAt = Date.now()
        entry.age = age
        entry.hasLoaded.value = true
        entry.failed.value = false
        entry.errorDetail.value = ""
        return entry.rows.value
      },
      (cause) => {
        if (request === entry.request) {
          entry.failed.value = true
          entry.errorDetail.value = cause?.response?.data?.detail || ""
        }
        return entry.rows.value
      },
    )
    .finally(() => {
      if (request !== entry.request) return
      entry.loading.value = false
      entry.inFlight = null
    })
  entry.inFlight = flight
  return flight
}

/** Forget `provider`'s cached catalog on every host, or every provider's. */
export function invalidateProviderModels(provider) {
  if (provider) providerEpochs.set(provider, (providerEpochs.get(provider) || 0) + 1)
  else globalEpoch++
}

export function _resetProviderModelsForTests() {
  caches = new WeakMap()
  providerEpochs.clear()
  globalEpoch = 0
}

// Catalogs and the saved inventory refresh independently. Bind cached rows to
// the current provider's local identities before displaying or switching them.
export function bindProviderPresets(rows, presets, provider, inventoryLoaded = false) {
  const byName = new Map()
  const userByModel = new Map()
  for (const preset of presets) {
    if ((preset.provider || preset.login_provider) !== provider) continue
    byName.set(preset.name, preset)
    if (preset.source !== "user") continue
    if (!userByModel.has(preset.model)) userByModel.set(preset.model, [])
    userByModel.get(preset.model).push(preset)
  }
  return rows.map((row) => {
    const exact = byName.get(row.id.replace(/[/@]/g, "-"))
    const aliases = userByModel.get(row.id) || []
    const draft = byName.get(row.preset?.name)
    if (exact?.source !== "user") {
      if (aliases.length > 1)
        return {
          ...row,
          has_preset: true,
          preset_choices: aliases.map((p) => p.name).sort(),
          latest_preset: undefined,
        }
      if (!aliases.length && row.preset_choices?.length && !inventoryLoaded) return row
    }
    const saved =
      exact?.source === "user" ? exact : aliases[0] || (draft?.model === row.id && draft)
    if (inventoryLoaded && !saved && row.has_preset) {
      // Refresh before reusing fields from a preset that vanished since discovery.
      return {
        ...row,
        preset: null,
        preset_choices: undefined,
        latest_preset: undefined,
        stalePreset: true,
      }
    }
    const preset = saved || row.preset
    // A same-name override can point at a completely different model.
    const bound = saved ? { ...row, preset, has_preset: true, preset_choices: undefined } : row
    // ``latest_preset`` refreshes the single saved preset bound to this row with
    // current provider facts. Binding can change which preset the row shows, or
    // reveal a same-name override pointing at another model; drop it then.
    const sameName = bound.latest_preset ? byName.get(bound.latest_preset.name) : null
    const boundLatest =
      bound.latest_preset &&
      preset?.name === bound.latest_preset.name &&
      preset?.model === row.id &&
      (!sameName || sameName.model === row.id)
        ? bound.latest_preset
        : undefined
    if (preset?.model && preset.model !== row.id) {
      return {
        ...bound,
        latest_preset: boundLatest,
        context_window: preset.context_window,
        max_context: preset.max_context,
        reasoning_levels: [],
      }
    }
    return { ...bound, latest_preset: boundLatest }
  })
}
