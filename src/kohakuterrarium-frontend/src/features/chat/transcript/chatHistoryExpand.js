import { nextTick } from "vue"
import { indexOfSemanticKey, semanticKey } from "./chatRenderWindow"
import { cssZoom } from "@/platform/textSize/cssZoom"

// Distance (px) from the top of the viewport at which continuous
// upward scrolling expands the render window without a click on
// "show earlier".
export const CHAT_AUTO_EXPAND_TOP_PX = 48

// Automatic (scroll / idle) expansion uses a smaller step than explicit
// (button) expansion so a scroll gesture never mounts a whole page at
// once. These mirror the render budgets in chatRenderWindow.js.
export const CHAT_HISTORY_AUTO_STEP = { unitBudget: 500, messageLimit: 100 }
export const CHAT_HISTORY_MANUAL_STEP = { unitBudget: 1000, messageLimit: 200 }

// Capture the first visible row's physical key and viewport offset.
export function captureSemanticAnchor(getViewportEl, getMessages) {
  const el = getViewportEl()
  if (!el) return null
  const viewportTop = el.getBoundingClientRect().top
  for (const wrapper of el.querySelectorAll("[data-message-id]")) {
    if (wrapper.getBoundingClientRect().bottom > viewportTop) {
      let key = null
      if (getMessages) {
        const id =
          typeof wrapper.getAttribute === "function"
            ? wrapper.getAttribute("data-message-id")
            : null
        const message = getMessages().find((m) => m != null && String(m.id) === String(id))
        key = semanticKey(message)
      }
      return { element: wrapper, offset: wrapper.getBoundingClientRect().top - viewportTop, key }
    }
  }
  return null
}

// Resolve the current semantic row after the DOM commit.
export function restoreSemanticAnchor(getViewportEl, getMessages, anchor) {
  if (!anchor) return
  let element = anchor.key == null && anchor.element?.isConnected ? anchor.element : null
  if (getMessages && anchor.key != null) {
    const messages = getMessages()
    const index = indexOfSemanticKey(messages, anchor.key)
    if (index >= 0) {
      const id = messages[index]?.id
      const vp = getViewportEl()
      if (vp) {
        for (const wrapper of vp.querySelectorAll("[data-message-id]")) {
          if (
            typeof wrapper.getAttribute === "function" &&
            String(wrapper.getAttribute("data-message-id")) === String(id)
          ) {
            element = wrapper
            break
          }
        }
      }
    }
  }
  if (!element) return
  const el = getViewportEl()
  if (!el) return
  const viewportTop = el.getBoundingClientRect().top
  const moved = element.getBoundingClientRect().top - viewportTop - anchor.offset
  el.scrollTop += moved / cssZoom(el)
}

function defaultScheduleIdle(callback) {
  if (typeof window !== "undefined" && typeof window.requestIdleCallback === "function") {
    return window.requestIdleCallback(callback, { timeout: 400 })
  }
  return setTimeout(callback, 120)
}

function defaultCancelIdle(handle) {
  if (typeof window !== "undefined" && typeof window.cancelIdleCallback === "function") {
    window.cancelIdleCallback(handle)
  } else {
    clearTimeout(handle)
  }
}

// Batches in a row that may add nothing visible before the reader must scroll again.
const MAX_EMPTY_BATCHES = 8

/** What ``expand`` returns for a batch that added no row the reader can see. */
export const EMPTY_BATCH = "empty"

// Waits before asking again for a batch that was refused because the history changed under it.
const REFUSED_RETRY_MS = 400
const MAX_REFUSED_RETRIES = 5

const initialFills = new WeakMap()

/**
 * Coordinate manual, scroll, and idle expansion with semantic compensation.
 *
 * `topDistance` is how far from the top (px) an automatic expansion starts.
 * With `continuous` it goes on until the reader is farther than that from the
 * top; `between` runs the next batch of these, at once or after a frame is drawn.
 * `initialFill.required` names a part of the first fill that has no page or time
 * limit. `captureAnchor` / `restoreAnchor` replace the row anchor, and `onBusy` /
 * `onError` report a load the reader is waiting for.
 */
export function createChatHistoryExpander({
  canExpand,
  expand,
  getViewportEl,
  getMessages,
  getContext,
  initialFill,
  onCompensated,
  topDistance = () => CHAT_AUTO_EXPAND_TOP_PX,
  continuous = false,
  between = (next) => next(),
  captureAnchor = () => captureSemanticAnchor(getViewportEl, getMessages),
  restoreAnchor = (anchor) => restoreSemanticAnchor(getViewportEl, getMessages, anchor),
  onBusy,
  onError,
  autoStep = CHAT_HISTORY_AUTO_STEP,
  manualStep = CHAT_HISTORY_MANUAL_STEP,
  scheduleIdle = defaultScheduleIdle,
  cancelIdle = defaultCancelIdle,
}) {
  let idleHandle = null
  let emptyBatches = 0
  let expanding = false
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
    if (disposed || expanding || !canExpand() || scrollTop > topDistance()) return false
    cancelInitialFill()
    // The interactive step mounts the batch a pending lookahead was going
    // to pre-mount, so supersede it: keeps at most one batch ahead of the
    // reading position, and keeps the setTimeout fallback from firing a
    // stale expansion mid-gesture.
    cancelIdleExpand()
    const context = getContext?.()
    runExpand(autoStep).then((outcome) => {
      // A scope switch or disposal during the in-flight expansion
      // invalidates the continuation: never re-arm the lookahead for a
      // scope the user did not scroll in.
      if (disposed || (getContext && getContext() !== context)) return
      // A batch that added nothing visible leaves the reader at the top
      // with no scroll event to come, so the next batch is asked for here.
      const top = getViewportEl()?.scrollTop
      if (continuous) {
        if (outcome === true || outcome === EMPTY_BATCH) {
          refusedRetries = 0
          between(() => {
            if (disposed || (getContext && getContext() !== context)) return
            const now = getViewportEl()?.scrollTop
            if (typeof now !== "number" || !maybeExpandAtTop(now)) scheduleIdleExpand()
          })
          return
        } else if (outcome === false) {
          retryRefused()
          return
        }
      } else if (outcome === EMPTY_BATCH && emptyBatches < MAX_EMPTY_BATCHES) {
        emptyBatches += 1
        if (typeof top === "number" && maybeExpandAtTop(top)) return
      }
      emptyBatches = 0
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
      runExpand(autoStep, { idle: true }).then(() => {
        // A scroll during the read was refused, and at the very top no other event follows it.
        const top = continuous ? getViewportEl()?.scrollTop : null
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
