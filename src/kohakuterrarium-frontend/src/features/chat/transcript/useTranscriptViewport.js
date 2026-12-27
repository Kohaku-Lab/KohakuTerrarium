/**
 * The transcript viewport of the v2 chat column: which messages are
 * mounted (render window), paging older history in, and keeping the view
 * pinned to the tail while it streams. Built on the shared chat modules:
 * chatRenderWindow (tail budget, semantic history anchors),
 * chatHistoryExpand (one expansion transaction for manual and scroll
 * paging), chatScrollScheduler (one rAF-coalesced scroll per commit).
 *
 * `chat` is the scoped chat store, `tabKey` the conversation shown,
 * `instanceId` the session handle (both computed refs); `positions` holds
 * each conversation's scroll offset and may outlive the column. `roomBelow`
 * is the px of empty room under the last row while a window covers the end:
 * the end is that of the text, and a reader may scroll on into the room, which
 * following the tail then keeps. Above the end only the rows around the reader
 * are mounted (rowsAround); `atEnd` tells whether the last one is. `fewRows` is
 * for one of many views on a page: it keeps few rows ready beyond what it shows.
 */

import {
  computed,
  nextTick,
  onActivated,
  onBeforeUnmount,
  onDeactivated,
  onMounted,
  onUnmounted,
  provide,
  ref,
  watch,
} from "vue"

import { BEHIND_TAB } from "@/features/chat/message/row/pacedContent"
import {
  createChatHistoryExpander,
  EMPTY_BATCH,
} from "@/features/chat/transcript/chatHistoryExpand"
import {
  CHAT_RENDER_MESSAGE_LIMIT,
  CHAT_RENDER_UNIT_BUDGET,
  chatViewState,
  findRenderWindowStart,
  indexOfSemanticKey,
  isTailRenderBudgetFull,
  semanticKey,
  useChatRenderWindow,
} from "@/features/chat/transcript/chatRenderWindow"
import { createChatScrollScheduler } from "@/features/chat/transcript/chatScrollScheduler"
import {
  capturePrependAnchor,
  captureReadingAnchor,
  restorePrependAnchor,
  restoreReadingAnchor,
} from "@/features/chat/transcript/readingAnchor"
import {
  keepPlace,
  messageOf,
  placeAt,
  placeBefore,
  placeReached,
} from "@/features/chat/transcript/keptPlaces"
import { createReaderGesture, isUpKey, isWriting } from "@/features/chat/transcript/readerGesture"
import { notWhenIdle, whenIdle } from "@/features/chat/transcript/idle"
import { createRowsAround, idOf, placeOf } from "@/features/chat/transcript/rowsAround"
import { noteView } from "@/features/chat/store/history/held"
import { smoothScroll } from "@/platform/device/motion"
import { cssZoom } from "@/platform/textSize/cssZoom"

// A place this near to the kept one is the kept one.
const SAME_PX = 2
const NEAR_BOTTOM_PX = 80
// A reader who scrolls up is at the end again only this close to it (a bounce at the end returns there).
const AT_END_PX = 2
// Frames the end must hold still before the view counts as having reached it.
const TAIL_STILL_FRAMES = 3
const TAIL_MAX_FRAMES = 20
// The same for a line that is put back after the page was loaded again.
const PLACE_STILL_FRAMES = 10
const PLACE_MAX_FRAMES = 120
// Earlier messages load when this little is left above the view, in view heights and at least in px.
const LOOKAHEAD_VIEWS = 2
const LOOKAHEAD_MIN_PX = 800
// The first fill leaves at least this many view heights of conversation, when there are that many.
const FILL_VIEWS = 3
// What is mounted when a conversation opens.
const FIRST_ROWS = { unitBudget: 80, messageLimit: 12 }
// What is mounted between two frames while the reader scrolls up, and on a slow computer.
const SCROLL_ROWS = { unitBudget: 30, messageLimit: 4 }
const SCROLL_ROWS_SLOW = { unitBudget: 15, messageLimit: 2 }
// What a press on the button for earlier messages mounts.
const MANUAL_ROWS = {
  unitBudget: CHAT_RENDER_UNIT_BUDGET,
  messageLimit: CHAT_RENDER_MESSAGE_LIMIT,
}
// Rows added at a time to a view at the end, while nothing else happens.
const GROW_ROWS = 5
// A computer that takes longer than this for them, twice, is slow. It stops at `FEW_ROWS`, as a
// view with `fewRows` does: the others are mounted only when they are read.
const GROW_MS = 25
const FEW_ROWS = { unitBudget: 250, messageLimit: 40 }
// How often in a row an older page may be refused before a search for a message gives up.
const READ_BACK_RETRIES = 3
// So many messages may come while a page is loaded again without the reader losing their place.
const MOST_NEW = 100
// Over more than so many heights of the view the reader does not glide.
const FAR_VIEWS = 3

/** Lets a frame be drawn between two parts of a longer piece of work. */
const nextTask = () => new Promise((resolve) => setTimeout(resolve, 0))

export function useTranscriptViewport({
  chat,
  tabKey,
  instanceId,
  positions = new Map(),
  roomBelow = ref(0),
  fewRows = false,
}) {
  const viewportEl = ref(null)
  const isNearBottom = ref(true)
  const forceScrollOnNextUpdate = ref(true)
  const scrollPositions = positions
  const scope = computed(() => ({ instanceId: instanceId.value, tab: tabKey.value }))
  const messages = computed(() => (tabKey.value ? chat.messagesByTab[tabKey.value] || [] : []))
  const processing = computed(() => (tabKey.value ? !!chat.processingByTab[tabKey.value] : false))

  const scrollKey = (inst = instanceId.value, tab = tabKey.value) =>
    inst && tab ? `${inst}:${tab}` : ""

  const textEnd = (el) => el.scrollHeight - roomBelow.value
  const tailTop = (el) => Math.max(0, textEnd(el) - el.clientHeight)
  // How far the reader scrolled into the room below, and where the last scroll to the end came to stand.
  let raised = 0
  let placedAt = 0
  function toEnd(el) {
    raised = Math.min(raised, roomBelow.value)
    el.scrollTop = roomBelow.value ? tailTop(el) + raised : el.scrollHeight
    placedAt = el.scrollTop
  }
  function noteRaised(el) {
    if (Math.abs(el.scrollTop - placedAt) < 1) return
    raised = Math.max(0, Math.min(roomBelow.value, el.scrollTop - tailTop(el)))
  }

  // False while a cached column is hidden: its detached element measures zero.
  let shown = true

  // Bumped whenever the reading intent changes; a pending page fetch from an older epoch is dropped.
  let readingEpoch = 0
  let disposed = false
  const kept = chatViewState(chat)
  const rows = useChatRenderWindow(messages, () => scrollKey(), kept.windowStarts, FIRST_ROWS)
  const {
    enterHistoryAt,
    expandHistory,
    growTail,
    isHistoryMode,
    leaveHistory: leaveWindowHistory,
    restoreHistory,
    windowMessages,
    windowStart,
  } = rows
  const atEnd = computed(() => rows.windowEnd.value === messages.value.length)

  const hasOlderHistory = computed(() =>
    tabKey.value ? !!chat.historyPageByTab?.[tabKey.value]?.hasOlder : false,
  )

  const hasEarlier = computed(() => windowStart.value > 0 || hasOlderHistory.value)
  const loadingEarlier = ref(false)
  const earlierFailed = ref(false)

  /** What the top of the transcript shows: "loading", "failed", "away" where only a machine that is away has the messages, "more", "start", or "" before a load. */
  const earlierState = computed(() => {
    const page = tabKey.value ? chat.historyPageByTab?.[tabKey.value] : null
    if (page?.loadFailed && chat.machineAwayAt?.(tabKey.value)) return "away"
    if (page?.loadFailed || (earlierFailed.value && hasEarlier.value)) return "failed"
    if (!page && !chat._historyLoaded) return "loading"
    if (page && !page.initialized) return page.pending || !chat._historyLoaded ? "loading" : ""
    if (hasEarlier.value) return loadingEarlier.value ? "loading" : "more"
    return page?.initialized && messages.value.length ? "start" : ""
  })

  const lookahead = () =>
    Math.max(LOOKAHEAD_MIN_PX, LOOKAHEAD_VIEWS * (viewportEl.value?.clientHeight || 0))

  /** Whether the mounted rows leave too little to scroll through. */
  function isShort() {
    const el = viewportEl.value
    return !!el && shown && el.clientHeight > 0 && textEnd(el) < FILL_VIEWS * el.clientHeight
  }

  const isSlow = () => kept.slowSteps > 1
  const keepsFew = () => fewRows || isSlow()
  const viewEnds = noteView(chat, {
    tab: () => tabKey.value,
    above: () => isHistoryMode.value || !isNearBottom.value || returning !== "",
    few: keepsFew,
  })
  /** How many rows above a view at the end can be mounted ahead of the reader. */
  const canGrow = () => {
    const list = messages.value
    const ahead = findRenderWindowStart(list, list.length, keepsFew() ? FEW_ROWS : {})
    return Math.max(0, windowStart.value - ahead)
  }

  function grow() {
    const began = performance.now()
    growTail(Math.min(GROW_ROWS, canGrow() || GROW_ROWS))
    nextTick(() => {
      // Reading the height has the new rows laid out.
      if (viewportEl.value?.scrollHeight && performance.now() - began > GROW_MS) kept.slowSteps += 1
    })
  }

  /** Mount rows until a view at the end is full, before it is drawn. */
  async function fillView() {
    const el = viewportEl.value
    const full = () => !shown || isHistoryMode.value || textEnd(el) >= el.clientHeight
    while (el && viewportEl.value === el && windowStart.value > 0 && !full()) {
      growTail(GROW_ROWS)
      await nextTick()
    }
  }

  // A message that comes takes no row from the start while there is room for both.
  watch(
    () => [scope.value, isHistoryMode.value, semanticKey(windowMessages.value[0])],
    ([now, above, first], [before, wasAbove, had]) => {
      if (now !== before || above || wasAbove || !had || first === had) return
      const at = indexOfSemanticKey(messages.value, had)
      const left = Math.min(windowStart.value - at, canGrow())
      if (at >= 0 && left > 0) growTail(left)
    },
  )

  // The view as last seen: its offset, the largest it could have, its size, the first mounted row
  // and the key of the last one.
  let lastScrollTop = 0
  let lastMaxTop = 0
  let lastHeight = 0
  let lastWidth = 0
  let lastWindowStart = 0
  let lastRow = ""
  const gesture = createReaderGesture({
    toEnd: () => (atEnd.value ? wantEnd() : scrollToBottom()),
    down: () => wantEnd(),
  })
  function remember(el) {
    lastScrollTop = el.scrollTop
    lastMaxTop = el.scrollHeight - el.clientHeight
    lastHeight = el.clientHeight
    lastWidth = el.clientWidth
    lastWindowStart = windowStart.value
    lastRow = semanticKey(windowMessages.value.at(-1))
  }

  /**
   * Whether the reader had no hand in it that a view at the end now has a smaller
   * offset: rows left the render window above it, the last one was replaced
   * (what came live by what was stored), the view got another size, the content got
   * shorter by at least as much, or it moved only a little, as when something was lower
   * for a moment between two looks (a browser that cuts the offset then does not give it
   * back), or rows took their real height while the view is `arriving` at the end.
   * Never while the reader makes a gesture.
   */
  function movedByLayout(el, arriving) {
    if (gesture.acting()) return false
    if (windowStart.value !== lastWindowStart) return true
    if (lastRow && !windowMessages.value.some((row) => semanticKey(row) === lastRow)) return true
    if (el.clientHeight !== lastHeight || el.clientWidth !== lastWidth) return true
    const shorter = lastMaxTop - (el.scrollHeight - el.clientHeight)
    const up = lastScrollTop - el.scrollTop
    // A search in the page makes no gesture; it brings what it found to the middle of the view.
    // The offset may be a fraction of a point, the heights are whole.
    if (shorter > up - 1) return true
    return up < (arriving ? el.clientHeight / 2 : NEAR_BOTTOM_PX)
  }

  const historyExpander = createChatHistoryExpander({
    initialFill: {
      owner: () => chat,
      generation: () => chat._instanceGeneration,
      key: () => tabKey.value,
      ready: () => !!viewportEl.value && !!chat.historyPageByTab?.[tabKey.value]?.historyId,
      atTail: () => shown && isNearBottom.value && !isHistoryMode.value,
      needsMore: () => {
        const state = chat.historyPageByTab?.[tabKey.value]
        return (
          state?.hasOlder &&
          !state.pending &&
          !state.hasNewer &&
          !keepsFew() &&
          (processing.value || chat._controllerForTab(tabKey.value)?.isCurrent()) &&
          !isTailRenderBudgetFull(messages.value)
        )
      },
      required: () =>
        !earlierFailed.value &&
        hasEarlier.value &&
        !chat.historyPageByTab?.[tabKey.value]?.hasNewer &&
        (canGrow() > 0 ||
          isShort() ||
          (processing.value && !chat.historyHoldsNewestTurn(tabKey.value))),
      mountMore: () => {
        if (windowStart.value === 0 || !(canGrow() || isShort())) return false
        grow()
        return true
      },
      prefetch: async () => {
        const tab = tabKey.value
        const prefetched = await chat.prefetchOlderHistory(tab)
        if (prefetched?.cached) await chat.readyOlderHistory?.(tab, nextTask)
        return prefetched
      },
      materialize: () => chat.materializeOlderHistory(tabKey.value),
      scroll: () => scrollToBottom(),
    },
    onCompensated: () => {
      cancelTailFrame()
      if (viewportEl.value) remember(viewportEl.value)
    },
    canExpand: () => shown && isHistoryMode.value && !earlierFailed.value && hasEarlier.value,
    topDistance: lookahead,
    between: (next) =>
      requestAnimationFrame(() => (around.leaveBelow() ? requestAnimationFrame(next) : next())),
    captureAnchor: () => capturePrependAnchor(viewportEl.value),
    restoreAnchor: (anchor) => restorePrependAnchor(viewportEl.value, anchor),
    onBusy: (busy) => {
      // Rows that are there already come before the reader sees that they are waited for.
      const el = viewportEl.value
      loadingEarlier.value =
        busy && (windowStart.value === 0 || !el || el.scrollTop < el.clientHeight)
    },
    onError: () => {
      earlierFailed.value = true
    },
    expand: async (step, { idle = false } = {}) => {
      const tab = tabKey.value
      if (!tab) return false
      if (windowStart.value > 0) {
        expandHistory(step)
        return true
      }
      if (!hasOlderHistory.value) return false
      const context = scrollKey()
      const epoch = readingEpoch
      const prefetched = await chat.prefetchOlderHistory(tab)
      if (prefetched?.cached) await chat.readyOlderHistory?.(tab, nextTask)
      if (
        disposed ||
        readingEpoch !== epoch ||
        scrollKey() !== context ||
        prefetched?.discarded ||
        idle
      )
        return false
      const anchor = capturePrependAnchor(viewportEl.value)
      const shownBefore = messages.value.length
      const applied = chat.materializeOlderHistory(tab, () => enterHistoryAt(windowStart.value))
      if (!applied?.applied) return false
      // While the reader scrolls, a page and its first rows do not come in the same frame.
      if (step === MANUAL_ROWS) expandHistory(step)
      return anchor || (messages.value.length === shownBefore ? EMPTY_BATCH : true)
    },
    getViewportEl: () => viewportEl.value,
    getContext: () => `${scrollKey()}:${readingEpoch}`,
    autoStep: () => (isSlow() ? SCROLL_ROWS_SLOW : SCROLL_ROWS),
    manualStep: MANUAL_ROWS,
  })

  function leaveHistory() {
    const wasAbove = isHistoryMode.value
    readingEpoch += 1
    historyExpander.cancelIdleExpand()
    around.stop()
    leaveWindowHistory()
    if (!wasAbove) return
    nextTick(async () => {
      await fillView()
      if (!isHistoryMode.value) historyExpander.startInitialFill()
    })
  }

  // Above the end the browser keeps the line that is read where it is while rows around it change.
  // A view at the end goes with the end instead: moved by the browser it would look scrolled up.
  watch(
    () => [viewportEl.value, isNearBottom.value && !isHistoryMode.value],
    ([el, follows]) => el && (el.style.overflowAnchor = follows ? "none" : ""),
    { flush: "sync" },
  )

  const around = createRowsAround({
    messages,
    rows,
    view: () => (shown && isHistoryMode.value ? viewportEl.value : null),
    end: textEnd,
    ahead: lookahead,
    slow: keepsFew,
    moved: remember,
    idle: { run: whenIdle, stop: notWhenIdle },
  })
  watch(
    () => messages.value.length,
    (now, before) => now > before && around.arrived(),
  )

  // The line at the top of the view while reading above the tail, kept for a width change to restore.
  let readingAnchor = null

  function updateNearBottom() {
    const el = viewportEl.value
    if (!el || !shown) return
    lookForEnd()
    isNearBottom.value =
      atEnd.value && textEnd(el) - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX
    remember(el)
    readingAnchor = isNearBottom.value ? null : captureReadingAnchor(el)
  }

  // The end of the text as last drawn: the browser scrolls no further, however much came since.
  let drawnEnd = Infinity
  // That end at the last gesture downwards, also as how far it was below the top of the last row.
  let wanted = null
  function wantEnd() {
    const el = viewportEl.value
    wanted = null
    if (!el || !shown || !atEnd.value || isNearBottom.value) return
    const row = [...el.querySelectorAll("[data-message-id]")].at(-1)
    const end = Math.min(drawnEnd, textEnd(el))
    if (row) wanted = { row, end, below: end - topOf(el, row) }
  }
  const topOf = (el, row) =>
    (row.getBoundingClientRect().top - el.getBoundingClientRect().top) / cssZoom(el) + el.scrollTop
  /** Whether the reader came to the end they turned to, which an answer may have moved on meanwhile. */
  function reachedWanted(el) {
    if (!wanted || !atEnd.value) return false
    // The last row is replaced when its turn ends.
    const { row, end, below } = wanted
    const at = row.isConnected ? topOf(el, row) + below : end
    return at - el.scrollTop - el.clientHeight <= AT_END_PX
  }

  // Whether the whole last line is in view: what is below it then is only the room of a figure.
  const seesEnd = ref(false)
  /** How far the end of the last line is below the top of the view, in px of the view. */
  function lastLineAt(el) {
    const row = el.firstElementChild?.lastElementChild
    return row ? topOf(el, row) + row.offsetHeight - el.scrollTop : Infinity
  }
  function lookForEnd() {
    const el = viewportEl.value
    if (el && shown) seesEnd.value = atEnd.value && lastLineAt(el) <= el.clientHeight + 1
  }

  function letGo(el) {
    lookForEnd()
    const left = textEnd(el) - el.scrollTop - el.clientHeight
    isNearBottom.value = atEnd.value && (gesture.acting() ? left < 1 : left <= AT_END_PX)
    remember(el)
    readingAnchor = isNearBottom.value ? null : captureReadingAnchor(el)
  }

  let tailFrame = null
  function cancelTailFrame() {
    if (tailFrame !== null) cancelAnimationFrame(tailFrame)
    tailFrame = null
  }

  let scrolledUp = false
  /**
   * Whether the view stands higher than last seen, and why: "layout" for a view
   * at the end that only the layout moved, "reader" for one that is let go now,
   * "" for neither. Asked before every scroll to the end, since the browser moves
   * the view before it says so with an event.
   */
  function noticeUp(el, arriving = tailFrame !== null) {
    if (!el || !shown || el.scrollTop >= lastScrollTop) return ""
    const following = isNearBottom.value && !isHistoryMode.value
    const resizing = resizeFrame !== null && !gesture.acting()
    if (following && (resizing || movedByLayout(el, arriving))) return "layout"
    gesture.movedUp()
    scrolledUp = true
    wanted = null
    cancelTailFrame()
    historyExpander.cancelInitialFill(true)
    if (!isHistoryMode.value) enterHistoryAt(windowStart.value)
    isNearBottom.value = false
    scrollScheduler.suppress()
    remember(el)
    return "reader"
  }

  /**
   * Scroll to the end and stay there while it moves: rows off screen are laid
   * out at a guessed height (`content-visibility`) and take their real one once
   * in view. Stops as soon as the reader scrolls up.
   */
  function goToTail(el) {
    cancelTailFrame()
    followGrowth = true
    let still = 0
    let frames = 0
    let at = 0
    let height = 0
    const go = () => {
      toEnd(el)
      at = el.scrollTop
      height = el.scrollHeight
      updateNearBottom()
    }
    const check = () => {
      tailFrame = null
      if (!shown || viewportEl.value !== el) return
      if (noticeUp(el, true) === "reader") return
      const dropped = el.scrollTop < at - 1
      if (!dropped && el.scrollHeight === height) still += 1
      else {
        still = 0
        go()
      }
      frames += 1
      if (still < TAIL_STILL_FRAMES && frames < TAIL_MAX_FRAMES)
        tailFrame = requestAnimationFrame(check)
    }
    go()
    tailFrame = requestAnimationFrame(check)
  }

  // A picture or data file that loads late makes the rows taller with no new message: a reader at
  // the end stays there. What the reader opens with a click or key does not move the view.
  let growthObserver = null
  let growthViewport = null
  let followGrowth = true
  const pauseGrowthFollow = () => (followGrowth = false)
  function observeGrowth(viewport) {
    stopGrowthObserver()
    const content = viewport.firstElementChild
    if (typeof ResizeObserver === "undefined" || !content) return
    growthObserver = new ResizeObserver(() => {
      if (!shown) return
      drawnEnd = textEnd(viewport)
      lookForEnd()
      if (!followGrowth || tailFrame !== null) return
      if (noticeUp(viewport) === "reader") return
      if (isNearBottom.value && !isHistoryMode.value) goToTail(viewport)
    })
    // With its padding, which keeps lines free of a figure on the composer.
    growthObserver.observe(content, { box: "border-box" })
    growthViewport = viewport
    viewport.addEventListener("click", pauseGrowthFollow, true)
    viewport.addEventListener("keydown", pauseGrowthFollow, true)
  }
  function stopGrowthObserver() {
    growthObserver?.disconnect()
    growthObserver = null
    drawnEnd = Infinity
    growthViewport?.removeEventListener("click", pauseGrowthFollow, true)
    growthViewport?.removeEventListener("keydown", pauseGrowthFollow, true)
    growthViewport = null
  }

  // A width change reflows the text: stay on the tail, or keep the same line at the top. A height
  // change (a composer that grows, a keyboard) covers or uncovers the end: a reader there stays there,
  // and one a little above it, who sees the last line, keeps it as far above the composer.
  let sizeObserver = null
  let viewportWidth = 0
  let viewportHeight = 0
  let resizeFrame = null
  // The space kept under the last row follows the resize later in the same frame, so the end is
  // reached again in the next one; until then a smaller offset is not the reader's.
  function keepEnd(viewport) {
    goToTail(viewport)
    if (resizeFrame !== null) return
    resizeFrame = requestAnimationFrame(() => {
      resizeFrame = null
      if (shown && viewportEl.value === viewport) goToTail(viewport)
    })
  }
  function cancelKeepEnd() {
    if (resizeFrame !== null) cancelAnimationFrame(resizeFrame)
    resizeFrame = null
  }
  /**
   * The view has another height: a reader above the end who had the last line in it keeps that
   * line as far above the composer. False when there is no such reader.
   */
  function keepLastLine(viewport) {
    const height = viewport.clientHeight
    if (!shown || !height || height === viewportHeight || isNearBottom.value || !atEnd.value)
      return false
    if (Math.abs(viewport.clientWidth - viewportWidth) >= 1) return false
    // The browser may have moved a view that became higher.
    const moved = viewport.scrollTop - lastScrollTop
    if (lastLineAt(viewport) + moved > viewportHeight + 1) return false
    viewport.scrollTop = lastScrollTop + viewportHeight - height
    viewportHeight = height
    remember(viewport)
    readingAnchor = captureReadingAnchor(viewport)
    return true
  }
  function observeSize(viewport) {
    sizeObserver?.disconnect()
    sizeObserver = null
    viewportWidth = viewport.clientWidth
    viewportHeight = viewport.clientHeight
    if (typeof ResizeObserver === "undefined") return
    sizeObserver = new ResizeObserver(() => {
      const width = viewport.clientWidth
      const height = viewport.clientHeight
      if (!shown || !width || !height) return
      const wasAtEnd =
        isNearBottom.value ||
        (atEnd.value && textEnd(viewport) - viewport.scrollTop - viewportHeight < NEAR_BOTTOM_PX)
      if (keepLastLine(viewport)) return
      lookForEnd()
      const resized = height !== viewportHeight
      viewportHeight = height
      if (Math.abs(width - viewportWidth) < 1) {
        if (resized && wasAtEnd && !isHistoryMode.value) keepEnd(viewport)
        return
      }
      viewportWidth = width
      if (isNearBottom.value && !isHistoryMode.value) return keepEnd(viewport)
      if (isNearBottom.value) toEnd(viewport)
      else restoreReadingAnchor(viewport, readingAnchor)
      updateNearBottom()
    })
    sizeObserver.observe(viewport)
  }

  function savePosition(inst = instanceId.value, tab = tabKey.value) {
    const el = viewportEl.value
    const key = scrollKey(inst, tab)
    // A column that hides and goes at once is told so before `shown` is.
    if (!el || !key || !shown || el.isConnected === false) return
    // A reader following the tail comes back to the tail, not to an offset the conversation has outgrown.
    const seen = isNearBottom.value
      ? null
      : placeOf(el, readingAnchor) || placeOf(el, captureReadingAnchor(el))
    // One that was only brought back stays as it was: a view stands on whole pixels of the screen.
    const before = kept.places.get(key)
    const same = seen && before?.id === seen.id && Math.abs(before.offset - seen.offset) < SAME_PX
    const place = same ? before : seen
    if (place) kept.places.set(key, place)
    else kept.places.delete(key)
    const at = place ? around.indexOf(place.id) : -1
    keepPlace(key, at < 0 ? null : placeAt(messages.value, at, place.offset, isWhole()))
    if (isNearBottom.value && !isHistoryMode.value) scrollPositions.delete(key)
    else scrollPositions.set(key, el.scrollTop)
  }

  const isWhole = () => !hasOlderHistory.value
  async function returnOrFill() {
    if (!(await returnToPlace())) historyExpander.startInitialFill()
  }

  // How often something other than the reload decided where the view goes.
  let sent = 0
  let returning = ""
  /**
   * Bring back the reader who was above the end when the page was loaded again,
   * unless they or something else move the view first. False without such a place, or
   * while the messages or the view are not there yet.
   */
  async function returnToPlace() {
    const key = scrollKey()
    const place = placeBefore(key)
    const loaded = chat.historyPageByTab?.[tabKey.value]?.historyId
    if (!place || !loaded || !viewportEl.value || !shown) return false
    if (returning === key) return true
    returning = key
    const before = sent
    // New messages may have come meanwhile; far more rows than that do not hold it either.
    const enough = messages.value.length + 2 * place.behind + MOST_NEW
    const row = await readBackTo(() => messageOf(messages.value, place, isWhole()), {
      enough: () => messages.value.length > enough,
    })
    const isMoved = () =>
      disposed || scrollKey() !== key || !viewportEl.value || !shown || sent !== before
    if (!row || isMoved() || !isNearBottom.value) {
      if (returning === key) returning = ""
      if (disposed || scrollKey() !== key) return true
      placeReached(key)
      if (!row && !isMoved() && isNearBottom.value) scrollToBottom()
      return false
    }
    forceScrollOnNextUpdate.value = false
    scrollScheduler.suppress()
    cancelTailFrame()
    cancelKeepEnd()
    isNearBottom.value = false
    around.stop()
    const index = messages.value.indexOf(row)
    around.showAround(index)
    const here = { id: idOf(row), offset: place.offset }
    const put = () => around.putBack(here)
    await nextTick()
    put()
    await settleAt(here.id, put)
    // Rows take their real height some frames after they are mounted.
    for (let still = 0, at = null, frames = 0; still < PLACE_STILL_FRAMES; frames += 1) {
      await new Promise((next) => requestAnimationFrame(next))
      if (isMoved() || gesture.acting() || frames > PLACE_MAX_FRAMES) break
      put()
      const { scrollHeight } = viewportEl.value
      still = scrollHeight === at ? still + 1 : 0
      at = scrollHeight
    }
    if (returning === key) returning = ""
    placeReached(key)
    if (isMoved()) return true
    updateNearBottom()
    savePosition()
    return true
  }

  /** Mount the rows a reader left this conversation at, or those of its end. */
  function restoreRows(key) {
    restoreHistory(key)
    const at = isHistoryMode.value ? around.indexOf(kept.places.get(key)?.id) : -1
    if (at >= 0) around.showAround(at)
  }

  /** Mount what the view needs around row `id`, then the rest little by little. */
  async function settleAt(id, put) {
    const context = scrollKey()
    await around.makeRoom(id)
    if (disposed || scrollKey() !== context) return
    put()
    around.follow()
    if (viewportEl.value) historyExpander.maybeExpandAtTop(viewportEl.value.scrollTop)
  }

  function restorePosition(inst = instanceId.value, tab = tabKey.value) {
    const el = viewportEl.value
    const key = scrollKey(inst, tab)
    if (!el || !key) return false
    const saved = scrollPositions.get(key)
    if (saved == null) {
      goToTail(el)
      return false
    }
    cancelTailFrame()
    const place = isHistoryMode.value ? kept.places.get(key) : null
    if (place && around.putBack(place)) {
      updateNearBottom()
      settleAt(place.id, () => around.putBack(place))
      return true
    }
    el.scrollTop = Math.max(0, Math.min(saved, el.scrollHeight - el.clientHeight))
    updateNearBottom()
    return true
  }

  function scrollToBottom() {
    leaveHistory()
    const el = viewportEl.value
    if (!el || !shown) return
    scrollScheduler.resume()
    goToTail(el)
    savePosition()
  }

  const scrollScheduler = createChatScrollScheduler({
    afterDomCommit: nextTick,
    requestFrame: (callback) => requestAnimationFrame(callback),
    cancelFrame: (id) => cancelAnimationFrame(id),
    shouldScroll: () => isNearBottom.value && noticeUp(viewportEl.value) !== "reader",
    scroll: scrollToBottom,
  })
  const scheduleScrollToBottom = (force = false) => scrollScheduler.schedule(force, scope.value)

  let scrollFrame = null
  let scrolledDown = false
  let touchY = null

  // A gesture upwards. Where nothing overflows no scroll event follows it, so the fill goes on instead.
  function onReachUp() {
    gesture.sign()
    wanted = null
    const el = viewportEl.value
    if (!el) return
    if (textEnd(el) <= el.clientHeight + 1) {
      historyExpander.startInitialFill()
      return
    }
    historyExpander.cancelInitialFill(true)
    if (isHistoryMode.value) historyExpander.maybeExpandAtTop(el.scrollTop)
  }

  /** Load the conversation or its earlier messages after a failure, or on request. */
  async function loadEarlier() {
    earlierFailed.value = false
    if (chat.historyPageByTab?.[tabKey.value]?.loadFailed) {
      await chat.ensureVisibleHistory(tabKey.value)
      return
    }
    await historyExpander.expandManual()
    if (viewportEl.value && isHistoryMode.value)
      historyExpander.maybeExpandAtTop(viewportEl.value.scrollTop)
  }

  const handlers = {
    onScroll() {
      const el = viewportEl.value
      if (el && returning === scrollKey() && !isNearBottom.value && !gesture.acting()) return
      // The event of a view that became higher comes before its observer.
      if (el && keepLastLine(el)) return
      if (noticeUp(el) === "layout") {
        goToTail(el)
        return
      }
      if (el) {
        noteRaised(el)
        scrolledDown ||= el.scrollTop > lastScrollTop
        remember(el)
      }
      if (scrollFrame !== null) return
      scrollFrame = requestAnimationFrame(() => {
        scrollFrame = null
        const view = shown ? viewportEl.value : null
        if (noticeUp(view) === "layout") {
          goToTail(view)
          return
        }
        // The end can move on before the event of a scroll to it arrives: only an upward scroll ends the following.
        const follows = isNearBottom.value && followGrowth && !isHistoryMode.value
        const down = scrolledDown || (view && view.scrollTop > lastScrollTop)
        if (scrolledUp && el) letGo(el)
        else if (view && (follows || !(down || isNearBottom.value))) remember(view)
        else updateNearBottom()
        if (view && !isNearBottom.value && reachedWanted(view)) scrollToBottom()
        if (isNearBottom.value) {
          wanted = null
          leaveHistory()
          scrollScheduler.resume()
          followGrowth = true
        } else if (el && scrolledUp) {
          historyExpander.maybeExpandAtTop(el.scrollTop)
        }
        if (view && isHistoryMode.value) {
          // Who pulls the scroll bar to the end of what is mounted wants the end.
          const left = textEnd(view) - view.scrollTop - view.clientHeight
          if (!atEnd.value && left <= AT_END_PX && gesture.pullsBar()) scrollToBottom()
          else around.scrolled()
        }
        scrolledUp = false
        scrolledDown = false
        lookForEnd()
        savePosition()
      })
    },
    onWheel(event) {
      if (event.deltaY < 0) onReachUp()
      else if (event.deltaY > 0) {
        gesture.turnDown()
        wantEnd()
      }
    },
    onKeydown(event) {
      if (isUpKey(event) && !isWriting(event.target)) onReachUp()
    },
    onTouchStart(event) {
      touchY = event.touches[0]?.clientY ?? null
    },
    onTouchMove(event) {
      const y = event.touches[0]?.clientY
      if (touchY != null && y > touchY) onReachUp()
      else if (touchY != null && y < touchY) wantEnd()
      touchY = y
    },
    onViewportReady(viewport) {
      viewportEl.value = viewport
      viewport.classList.add("chat-messages-viewport")
      gesture.attach(viewport)
      observeSize(viewport)
      observeGrowth(viewport)
      nextTick(() => {
        if (viewportEl.value !== viewport) return
        forceScrollOnNextUpdate.value = !restorePosition()
        fillView()
        returnToPlace()
      })
    },
  }

  // The transcript element unmounts while the conversation is empty; keep its offset, drop the handle.
  function detach() {
    if (!viewportEl.value) return
    savePosition()
    cancelTailFrame()
    viewportEl.value = null
    gesture.detach()
    sizeObserver?.disconnect()
    sizeObserver = null
    stopGrowthObserver()
    readingAnchor = null
    if (scrollFrame !== null) {
      cancelAnimationFrame(scrollFrame)
      scrollFrame = null
    }
  }

  // A cheap signature of the tail drives autoscroll; the full list is never compared.
  const tailSignature = computed(() => {
    const list = messages.value
    const last = list[list.length - 1]
    if (!last) return "0"
    const contentLen =
      typeof last.content === "string"
        ? last.content.length
        : Array.isArray(last.content)
          ? last.content.length
          : 0
    const parts = Array.isArray(last.parts)
      ? last.parts
          .map((part) =>
            part.type === "text"
              ? `t:${part.content?.length || 0}`
              : `o:${part.status || ""}:${part.result?.length || 0}:${part.children?.length || 0}`,
          )
          .join("|")
      : ""
    return `${list.length}:${last.id}:${last.role}:${contentLen}:${parts}`
  })

  watch(
    () => [scope.value, tailSignature.value],
    ([s, next], previous) => {
      const [prevScope, prev] = previous || []
      if (s !== prevScope || !prev || next === prev) return
      const force = forceScrollOnNextUpdate.value
      forceScrollOnNextUpdate.value = false
      scheduleScrollToBottom(force)
    },
  )

  watch(
    () => [scope.value, processing.value],
    ([s, on], previous) => {
      if (s === previous?.[0] && on) scheduleScrollToBottom()
    },
  )

  watch(
    scope,
    (next, previous) => {
      readingEpoch += 1
      historyExpander.cancelInitialFill()
      scrolledUp = false
      wanted = null
      scrollScheduler.invalidate()
      scrollScheduler.resume()
      historyExpander.cancelIdleExpand()
      if (scrollFrame !== null) {
        cancelAnimationFrame(scrollFrame)
        scrollFrame = null
      }
      if (previous?.instanceId && previous.tab) savePosition(previous.instanceId, previous.tab)
      around.stop()
      restoreRows(scrollKey(next.instanceId, next.tab))
      nextTick(() => {
        if (next !== scope.value) return
        forceScrollOnNextUpdate.value = !restorePosition(next.instanceId, next.tab)
        fillView()
      })
    },
    { immediate: true },
  )

  // A refused older-page fetch resumes once the turn ends, so a reader parked at the top needs no new gesture.
  watch(processing, (on) => {
    if (on || !isHistoryMode.value) return
    if (viewportEl.value) historyExpander.maybeExpandAtTop(viewportEl.value.scrollTop)
  })

  // A new connection is a new chance for a load that failed.
  watch(
    () => [scope.value, chat.wsStatus],
    () => (earlierFailed.value = false),
  )

  watch(
    () => [scope.value, chat._instanceGeneration, chat.historyPageByTab?.[tabKey.value]?.historyId],
    () => {
      if (!chat.historyPageByTab?.[tabKey.value]?.historyId) historyExpander.cancelInitialFill()
      else nextTick(returnOrFill)
    },
    { flush: "post" },
  )

  // After the user sends or asks for the latest: return to the tail and follow the reply.
  function followAfterSend() {
    // A gesture upwards that is just over ends here: the rows that leave now are not moved by it.
    gesture.turnDown()
    sent += 1
    isNearBottom.value = true
    leaveHistory()
    scrollScheduler.resume()
    scheduleScrollToBottom(true)
  }

  /**
   * Bring message `id` into view, widening the render window when it lies above it;
   * `block` is the edge of the view it goes to, `behavior` how. One far away is there at once.
   */
  async function scrollToMessage(id, { block = "center", behavior = smoothScroll() } = {}) {
    const index = messages.value.findIndex((m) => m.id === id)
    if (index < 0) return
    sent += 1
    wanted = null
    scrollScheduler.suppress()
    cancelTailFrame()
    isNearBottom.value = false
    const show = (how) => {
      const view = viewportEl.value
      const row = view?.querySelector(`[data-message-id="${CSS.escape(String(id))}"]`)
      if (!row) return
      const [at, from] = [row.getBoundingClientRect(), view.getBoundingClientRect()]
      const isFar = Math.abs(at.top - from.top) > FAR_VIEWS * from.height
      row.scrollIntoView?.({ behavior: isFar ? "instant" : how, block })
    }
    if (index >= windowStart.value && index < rows.windowEnd.value) return show(behavior)
    // Other rows take the place of those in view, so there is no way to show between them.
    readingEpoch += 1
    around.stop()
    around.showAround(index)
    await nextTick()
    await settleAt(String(id), () => show("instant"))
  }

  /**
   * The row `find()` returns, reading older pages until there is one. Null when
   * the conversation has none, `enough()` of it was read, or another one is shown meanwhile.
   * `until(record)` tells which records are far enough, so that all pages up to there are put
   * in at once.
   */
  async function readBackTo(find, { until = null, enough = () => false } = {}) {
    const context = scrollKey()
    let refused = 0
    for (;;) {
      const row = find()
      if (row || !hasOlderHistory.value || refused > READ_BACK_RETRIES || enough())
        return row || null
      const tab = tabKey.value
      const page = await chat.prefetchOlderHistory(tab, until)
      if (disposed || scrollKey() !== context) return null
      const keep = () => enterHistoryAt(windowStart.value)
      if (page?.discarded || !chat.materializeOlderHistory(tab, keep)?.applied) refused += 1
      else refused = 0
    }
  }

  /** Show a conversation that was just opened at the row `find()` returns; null without one. */
  async function openAt(find, until = null) {
    sent += 1
    // The column goes to where the reader was before.
    await nextTick()
    forceScrollOnNextUpdate.value = false
    const row = await readBackTo(find, { until })
    if (row) await scrollToMessage(row.id, { block: "start", behavior: "instant" })
    return row
  }

  async function reloadHistory() {
    historyExpander.cancelInitialFill(true)
    if (chat.historyPageByTab[tabKey.value]?.hasNewer) await chat.refreshHistoryHead(tabKey.value)
    else await chat.initHistoryPage(tabKey.value)
  }

  onMounted(() => nextTick(() => historyExpander.startInitialFill()))
  // A cached column's element is re-inserted on activation, which resets its scroll offset:
  // a reader who was following the tail returns to it, anyone else to their saved offset.
  let followingWhenHidden = true
  const behindTab = ref(false)
  provide(BEHIND_TAB, behindTab)
  onDeactivated(() => {
    behindTab.value = true
    followingWhenHidden = isNearBottom.value && !isHistoryMode.value
    shown = false
  })
  onActivated(() => {
    if (shown) return
    shown = true
    behindTab.value = false
    nextTick(() => {
      if (!viewportEl.value) return
      if (followingWhenHidden) scrollToBottom()
      else restorePosition()
      returnOrFill()
    })
  })
  onBeforeUnmount(() => savePosition())
  onUnmounted(() => {
    disposed = true
    viewEnds()
    readingEpoch += 1
    scrollScheduler.dispose()
    historyExpander.dispose()
    around.stop()
    gesture.detach()
    sizeObserver?.disconnect()
    stopGrowthObserver()
    cancelTailFrame()
    if (scrollFrame !== null) cancelAnimationFrame(scrollFrame)
  })

  return {
    viewportEl,
    isNearBottom,
    seesEnd,
    messages,
    tailSignature,
    processing,
    windowMessages,
    windowStart,
    hasOlderHistory,
    isHistoryMode,
    atEnd,
    enterHistoryAt,
    handlers,
    detach,
    scrollToBottom,
    scheduleScrollToBottom,
    followAfterSend,
    notReading: gesture.drop,
    scrollToMessage,
    readBackTo,
    openAt,
    earlierState,
    loadEarlier,
    reloadHistory,
  }
}
