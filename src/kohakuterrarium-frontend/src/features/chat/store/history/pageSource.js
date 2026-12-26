import { mergeRawRecords, physicalKey } from "./projection"
import { isUpToDate } from "./upToDate"

export function createHistoryPageSource({
  fetchPage,
  fetchDetail,
  getSourceKey,
  getInstanceGeneration,
  // Where the conversation on screen stands, as `upToDate.js` compares it.
  getStand,
  pageSize = 400,
  onResetRequired,
  // How many records may be held, as `{ most, keep }`, or null for all.
  room = () => null,
}) {
  let generation = 0
  let headSequence = 0
  let pendingHead = null
  let inFlight = 0
  let window = null
  let suffix = []
  // Records before which older ones can be asked for: `{ key, before }`, oldest first.
  let edges = []
  let metadata = null
  let suffixFence = null
  let resetRequired = false
  // The window came from the snapshot fallback for an empty event stream.
  let snapshotFallback = false
  const cache = new Map()
  // The whole range with the cached older page in front: `{ page, suffix, records }`.
  let longer = null
  const pendingOlder = new Map()

  function capture() {
    return { of: [generation, getSourceKey(), getInstanceGeneration()], stood: getStand() }
  }
  /** Whether what was asked for at `fence` still belongs here and, if `strict`, shows the newest. */
  function isCurrent(fence, strict = true, payload = null) {
    return (
      !!fence &&
      capture().of.every((value, index) => value === fence.of[index]) &&
      (!strict || isUpToDate(payload, fence.stood, getStand()))
    )
  }
  /** The same of the records held, whose end came with the head read last. */
  function isHeadCurrent(strict = true) {
    return isCurrent(suffixFence, strict, metadata?.payload)
  }
  function reset() {
    generation += 1
    headSequence += 1
    pendingHead = null
    window = null
    resetRequired = false
    snapshotFallback = false
    suffix = []
    edges = []
    metadata = null
    suffixFence = null
    longer = null
    cache.clear()
    pendingOlder.clear()
    return { discarded: false }
  }
  function invalidate() {
    reset()
    onResetRequired?.()
    resetRequired = true
    return { discarded: true, resetRequired: true }
  }
  async function request(options, initialPayload, strict = true) {
    const fence = capture()
    const fetchedAt = Date.now()
    inFlight += 1
    try {
      const payload = initialPayload ?? (await fetchPage({ limit: pageSize, ...options }))
      if (!isCurrent(fence, strict, payload)) return { discarded: true, resetRequired: false }
      const page = payload?.history_page
      if (!page) return { discarded: false, legacy: true, payload, fetchedAt, fence }
      if (page.reset_required) return invalidate()
      if (window && (page.history_id !== window.historyId || page.stream !== window.stream)) {
        return invalidate()
      }
      const records = page.stream === "events" ? payload.events : payload.messages
      return {
        discarded: false,
        records: Array.isArray(records) ? records : [],
        page,
        payload,
        fetchedAt,
        fence,
      }
    } finally {
      inFlight -= 1
    }
  }
  function setWindow(page) {
    window = {
      before: page.before ?? null,
      after: page.after ?? null,
      hasOlder: !!page.has_older,
      hasNewer: !!page.has_newer,
      historyId: page.history_id ?? null,
      stream: page.stream,
      resetRequired: false,
    }
  }
  /** Where the records of a page begin. */
  function edgeOf(records, page) {
    const key = physicalKey(records[0])
    return key != null && page.before != null ? [{ key, before: page.before }] : []
  }
  /** Drop the oldest records once there are more than `room` allows. */
  function letGo() {
    const { most, keep } = room() || {}
    if (!most || suffix.length <= most) return
    const places = new Map(suffix.map((record, index) => [physicalKey(record), index]))
    const last = suffix.length - keep
    const at = edges.findLastIndex(({ key }) => places.get(key) > 0 && places.get(key) <= last)
    if (at < 0) return
    edges = edges.slice(at)
    suffix = suffix.slice(places.get(edges[0].key))
    window.before = edges[0].before
    window.hasOlder = true
    longer = null
    cache.clear()
  }
  function applied(head = false) {
    return { discarded: false, applied: true, records: [...suffix], head, ...metadata }
  }
  /** All records with the cached `page` in front; the same list for as long as both stay. */
  function longerWith(page) {
    if (longer?.page !== page || longer.suffix !== suffix)
      longer = { page, suffix, records: mergeRawRecords(page.records, suffix) }
    return longer.records
  }
  const source = {
    getWindow: () => (window ? { ...window } : null),
    getRecords: () => [...suffix],
    isCurrent: () => isHeadCurrent(),
    getState: () => ({
      pending: inFlight > 0,
      resetRequired,
      sourceKey: getSourceKey(),
      hasOlder: !!window?.hasOlder,
      hasNewer: !!window?.hasNewer,
      hasCachedOlder: cache.has(window?.before),
    }),
    async initialize({ initialPayload, ...options } = {}) {
      reset()
      const sequence = headSequence
      let result = await request(options, initialPayload)
      if (result.discarded || sequence !== headSequence)
        return { discarded: true, resetRequired: result.resetRequired }
      if (result.legacy) return result
      if (
        result.page.stream === "events" &&
        !result.records.length &&
        !result.page.has_older &&
        result.page.before == null &&
        options.stream == null
      ) {
        result = await request({ stream: "snapshot" })
        if (result.discarded || sequence !== headSequence)
          return { discarded: true, resetRequired: result.resetRequired }
        if (result.legacy) return result
        snapshotFallback = true
      }
      suffix = result.records
      edges = edgeOf(result.records, result.page)
      suffixFence = result.fence
      metadata = { payload: result.payload, fetchedAt: result.fetchedAt }
      setWindow(result.page)
      return applied(true)
    },
    // ``live`` reads an older page while the head keeps changing under a
    // running turn: live changes do not invalidate records that precede them.
    // ``until`` reads on, as one page, to the one with a record of which it is true.
    async prefetchOlder({ live = false, until = null } = {}) {
      const strict = !live
      if (strict && window && isHeadCurrent(false) && !isHeadCurrent()) {
        const refreshed = await source.refreshHead()
        if (refreshed.discarded) return refreshed
      }
      const before = window?.before
      if (before == null || !window.hasOlder || !isHeadCurrent(strict))
        return { discarded: false, cached: false }
      if (cache.has(before)) return { discarded: false, cached: true, boundary: before }
      const pendingKey = `${live}:${before}`
      if (pendingOlder.has(pendingKey)) return pendingOlder.get(pendingKey)
      const promise = (async () => {
        let result = null
        const pages = []
        do {
          const asked = result?.page.before ?? before
          const { historyId, stream } = window
          const options = { before: asked, history_id: historyId, stream }
          result = await request(options, undefined, strict)
          if (result.discarded) return result
          if (result.legacy) return invalidate()
          pages.unshift(result.records)
        } while (until && result.page.has_older && !result.records.some(until))
        cache.set(before, { ...result, records: mergeRawRecords(pages.flat(), []) })
        return { discarded: false, cached: true, boundary: before }
      })()
      pendingOlder.set(pendingKey, promise)
      try {
        return await promise
      } finally {
        if (pendingOlder.get(pendingKey) === promise) pendingOlder.delete(pendingKey)
      }
    },
    /** What `materializeCachedOlder` is going to give, or null while no older page waits. */
    peekCachedOlder() {
      const cached = cache.get(window?.before)
      if (!cached || !isCurrent(cached.fence, false)) return null
      return { records: longerWith(cached), stream: window.stream, ...metadata }
    },
    materializeCachedOlder(beforeApply, { live = false } = {}) {
      const cached = cache.get(window?.before)
      if (!cached || window?.hasNewer || !isCurrent(cached.fence, false) || !isHeadCurrent(!live))
        return { discarded: true, merged: false }
      beforeApply?.()
      cache.delete(window.before)
      suffix = longerWith(cached)
      longer = null
      edges.unshift(...edgeOf(cached.records, cached.page))
      window.before = cached.page.before
      window.hasOlder = !!cached.page.has_older
      return {
        ...applied(),
        // Not a copy: work that was done ahead knows the list by itself.
        records: suffix,
        merged: true,
        before: window.before,
        hasOlder: window.hasOlder,
        // Present only for a live merge: the page that was added in front.
        ...(live ? { older: cached.records } : {}),
      }
    },
    async ensureOlder() {
      if (cache.has(window?.before)) {
        const result = source.materializeCachedOlder()
        return { ...result, action: "materialized", resetRequired: false }
      }
      const result = await source.prefetchOlder()
      return {
        ...result,
        action: result.cached ? "prefetched" : "none",
        resetRequired: !!result.resetRequired,
      }
    },
    async refreshHead() {
      if (pendingHead) return pendingHead
      if (!window || !isHeadCurrent(false)) return { discarded: true, applied: false }
      // A session that started empty has events once a turn ran: read those, with their turn ids.
      if (snapshotFallback) return source.initialize()
      const sequence = ++headSequence
      const fence = capture()
      const promise = (async () => {
        let after = window.after
        let records = []
        const found = []
        let result
        for (let pageCount = 0; pageCount < 32; pageCount++) {
          result = await request({
            ...(after != null ? { after } : {}),
            history_id: window.historyId,
            stream: window.stream,
          })
          if (
            result.discarded ||
            sequence !== headSequence ||
            !isCurrent(fence, true, result.payload)
          )
            return { discarded: true, resetRequired: result.resetRequired }
          if (result.legacy) return invalidate()
          records = mergeRawRecords(records, result.records)
          found.push(...edgeOf(result.records, result.page))
          const next = result.page.after ?? after
          if (!result.page.has_newer) {
            after = next
            break
          }
          if (next === after) return invalidate()
          after = next
        }
        suffix = mergeRawRecords(suffix, records)
        edges.push(...found)
        suffixFence = result.fence
        window.after = after
        window.hasNewer = !!result.page.has_newer
        metadata = { payload: result.payload, fetchedAt: result.fetchedAt }
        letGo()
        return applied(true)
      })()
      pendingHead = promise
      try {
        return await promise
      } finally {
        if (pendingHead === promise) pendingHead = null
      }
    },
    async loadRecord(key) {
      const record = suffix.find((item) => item._history_key === key)
      if (!record?._history_truncated || !record._history_detail || !isHeadCurrent())
        return { discarded: true }
      const fence = capture()
      const { stream, historyId } = window
      const detail = await fetchDetail({
        stream,
        history_id: historyId,
        ref: record._history_detail,
      })
      if (!isCurrent(fence) || !isHeadCurrent()) return { discarded: true }
      if (
        detail.history_page?.history_id !== historyId ||
        detail.history_page?.stream !== stream ||
        detail.record?._history_key !== key
      )
        return { discarded: true }
      suffix = suffix.map((item) => (item._history_key === key ? detail.record : item))
      return applied()
    },
    reset,
  }
  return source
}
