import { nextTick } from "vue"
import { notWhenIdle, whenIdle } from "./idle"

/** What ``expand`` returns for a batch that added no row the reader can see. */
export const EMPTY_BATCH = "empty"

// Waits before asking again for a batch that was refused because the history changed under it.
const REFUSED_RETRY_MS = 400
const MAX_REFUSED_RETRIES = 5

const initialFills = new WeakMap()

/**
 * Coordinate manual, scroll, and idle expansion, and keep the reader's place in them.
 *
 * `topDistance` is how far from the top (px) an automatic expansion starts. It goes on
 * until the reader is farther than that from the top; `between` runs the next batch of
 * these, at once or after a frame is drawn. `initialFill.required` names a part of the
 * first fill that has no page or time limit. `captureAnchor` / `restoreAnchor` hold the
 * reader's place, and `onBusy` / `onError` report a load the reader is waiting for.
 */
export function createChatHistoryExpander({
  canExpand,
  expand,
  getViewportEl,
  getContext,
  initialFill,
  onCompensated,
  topDistance,
  between = (next) => next(),
  captureAnchor,
  restoreAnchor,
  onBusy,
  onError,
  autoStep,
  manualStep,
  scheduleIdle = whenIdle,
  cancelIdle = notWhenIdle,
}) {
  let idleHandle = null
  let expanding = false
  // The next batch is waited for already, so a scroll before it asks for none.
  let nextComes = false
  let disposed = false
  let fillState = null
  let fillHandle = null
  let refusedRetries = 0
  let retryTimer = null

  function getFillState() {
    const owner = initialFill.owner()
    const generation = initialFill.generation()
    let session = initialFills.get(owner)
    if (!session || session.generation !== generation) {
      session = { generation, tabs: new Map() }
      initialFills.set(owner, session)
    }
    const key = initialFill.key()
    let state = session.tabs.get(key)
    if (!state) session.tabs.set(key, (state = { claimed: false, cancelled: false, run: null }))
    return state
  }

  function cancelInitialFill(recordIntent = false) {
    const state = recordIntent && initialFill ? getFillState() : fillState
    if (state) {
      state.claimed = true
      state.cancelled = true
    }
    if (fillHandle !== null) cancelIdle(fillHandle)
    fillHandle = null
    if (state?.run) {
      state.run = null
      if (!disposed) onBusy?.(false)
    }
  }

  /** Fill the tail once per conversation; a later call only completes its required part. */
  function startInitialFill() {
    if (disposed || !initialFill?.ready()) return
    const owner = initialFill.owner()
    const key = initialFill.key()
    const generation = initialFill.generation()
    const required = () => !!initialFill.required?.()
    const state = getFillState()
    if (state.run) return
    const again = state.claimed
    if (again && !required()) return
    fillState = state
    state.claimed = true
    state.cancelled = false
    const deadline = Date.now() + 1500
    let pages = 0
    const run = (state.run = {})
    const current = () =>
      !disposed &&
      state.run === run &&
      !state.cancelled &&
      initialFill.owner() === owner &&
      initialFill.key() === key &&
      initialFill.generation() === generation &&
      initialFill.atTail()
    const wanted = () =>
      current() &&
      (required() || (!again && Date.now() < deadline && pages < 3 && initialFill.needsMore()))
    const stop = () => {
      if (state.run !== run) return
      state.run = null
      if (!disposed) onBusy?.(false)
    }
    const step = async () => {
      if (await initialFill.mountMore?.()) return true
      if (required()) onBusy?.(true)
      const result = await initialFill.prefetch()
      if (!wanted() || result?.discarded || !initialFill.materialize()?.applied) return false
      pages += 1
      return true
    }
    const schedule = (refused = 0) => {
      if (!wanted()) return stop()
      fillHandle = scheduleIdle(async () => {
        fillHandle = null
        if (!wanted()) return stop()
        try {
          const more = await step()
          if (more) {
            await nextTick()
            if (!current()) return stop()
            initialFill.scroll()
            return schedule()
          }
          // The required part is asked for again when the history changed under the read.
          if (current() && required() && refused < MAX_REFUSED_RETRIES) return schedule(refused + 1)
        } catch (error) {
          console.warn("[chat] initial history fill failed", error)
          if (current() && required()) onError?.(error)
        }
        stop()
      })
    }
    schedule()
  }

  async function expandAndCompensate(step, intent) {
    const context = getContext?.()
    const preAnchor = captureAnchor()

    const result = await expand(step, intent)
    await nextTick()

    if (getContext && getContext() !== context) return false
    if (result === false) return false
    const anchor = result && typeof result === "object" ? result : preAnchor
    restoreAnchor(anchor)
    onCompensated?.()
    return result === EMPTY_BATCH ? EMPTY_BATCH : true
  }

  async function runExpand(step, intent = { idle: false }) {
    expanding = true
    if (!intent.idle) onBusy?.(true)
    try {
      return await expandAndCompensate(step, intent)
    } catch (error) {
      // Scroll-handler-originated work must never surface as an
      // unhandled rejection.
      console.warn("[chat] history expansion failed", error)
      if (!intent.idle && !disposed) onError?.(error)
    } finally {
      expanding = false
      if (!intent.idle && !disposed) onBusy?.(false)
    }
  }

  function maybeExpandAtTop(scrollTop) {
    if (disposed || expanding || nextComes || !canExpand() || scrollTop > topDistance())
      return false
    cancelInitialFill()
    // The interactive step mounts the batch a pending lookahead was going
    // to pre-mount, so supersede it: keeps at most one batch ahead of the
    // reading position, and keeps the setTimeout fallback from firing a
    // stale expansion mid-gesture.
    cancelIdleExpand()
    const context = getContext?.()
    runExpand(autoStep()).then((outcome) => {
      // A scope switch or disposal during the in-flight expansion
      // invalidates the continuation: never re-arm the lookahead for a
      // scope the user did not scroll in.
      if (disposed || (getContext && getContext() !== context)) return
      if (outcome === false) return retryRefused()
      if (outcome === true || outcome === EMPTY_BATCH) {
        refusedRetries = 0
        nextComes = true
        // The reader may be at the top still, with no scroll event to come.
        between(() => {
          nextComes = false
          if (disposed || (getContext && getContext() !== context)) return
          const now = getViewportEl()?.scrollTop
          if (typeof now !== "number" || !maybeExpandAtTop(now)) scheduleIdleExpand()
        })
        return
      }
      scheduleIdleExpand()
    })
    return true
  }

  function retryRefused() {
    if (retryTimer !== null) return
    if (refusedRetries >= MAX_REFUSED_RETRIES) {
      refusedRetries = 0
      return
    }
    refusedRetries += 1
    retryTimer = setTimeout(() => {
      retryTimer = null
      const top = getViewportEl()?.scrollTop
      if (typeof top === "number") maybeExpandAtTop(top)
    }, REFUSED_RETRY_MS)
  }

  function scheduleIdleExpand() {
    if (disposed || idleHandle !== null || expanding || !canExpand()) return
    idleHandle = scheduleIdle(() => {
      idleHandle = null
      if (disposed || !canExpand()) return
      runExpand(autoStep(), { idle: true }).then(() => {
        // A scroll during the read was refused, and at the very top no other event follows it.
        const top = getViewportEl()?.scrollTop
        if (typeof top === "number") maybeExpandAtTop(top)
      })
    })
  }

  function cancelIdleExpand() {
    if (retryTimer !== null) clearTimeout(retryTimer)
    retryTimer = null
    if (idleHandle === null) return
    cancelIdle(idleHandle)
    idleHandle = null
  }

  // Explicit "show earlier" button expansion. Shares the coordinator with
  // automatic expansion but uses the larger manual budget.
  function expandManual() {
    cancelInitialFill(true)
    if (disposed) return Promise.resolve()
    cancelIdleExpand()
    if (expanding) return Promise.resolve()
    return runExpand(manualStep)
  }

  function dispose() {
    disposed = true
    cancelInitialFill()
    cancelIdleExpand()
  }

  return {
    startInitialFill,
    cancelInitialFill,
    cancelIdleExpand,
    dispose,
    expandManual,
    maybeExpandAtTop,
    scheduleIdleExpand,
  }
}
