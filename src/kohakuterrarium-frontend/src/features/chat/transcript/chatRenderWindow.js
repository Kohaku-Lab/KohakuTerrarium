import { computed, ref, toRaw } from "vue"

export const CHAT_RENDER_UNIT_BUDGET = 1000
export const CHAT_RENDER_MESSAGE_LIMIT = 200
export const CHAT_RENDER_MIN_MESSAGES = 2
// Automatic expansion (scroll-to-top / idle lookahead) grows the window
// in smaller steps than the explicit "show earlier" button so the mount
// cost never lands on the interaction path all at once.
export const CHAT_RENDER_EXPAND_UNIT_BUDGET = 500
export const CHAT_RENDER_EXPAND_MESSAGE_LIMIT = 100

function directChildCount(items) {
  if (!Array.isArray(items)) return 0
  return items.reduce((total, item) => {
    const children = Array.isArray(item?.children) ? item.children.length : 0
    const resultParts = Array.isArray(item?.resultParts) ? item.resultParts.length : 0
    return total + children + resultParts
  }, 0)
}

export function messageRenderUnits(message) {
  const parts = Array.isArray(message?.parts) ? message.parts : []
  if (message?.role === "assistant" && parts.length) {
    return 1 + parts.length + directChildCount(parts)
  }

  const contentParts = Array.isArray(message?.contentParts) ? message.contentParts : []
  const toolCalls = Array.isArray(message?.tool_calls) ? message.tool_calls : []
  return 1 + contentParts.length + toolCalls.length + directChildCount(toolCalls)
}

export function findRenderWindowStart(
  messages,
  end = messages.length,
  {
    unitBudget = CHAT_RENDER_UNIT_BUDGET,
    messageLimit = CHAT_RENDER_MESSAGE_LIMIT,
    minMessages = CHAT_RENDER_MIN_MESSAGES,
  } = {},
) {
  const boundedEnd = Math.max(0, Math.min(end, messages.length))
  let start = boundedEnd
  let units = 0
  let count = 0

  while (start > 0 && count < messageLimit) {
    const nextUnits = messageRenderUnits(messages[start - 1])
    if (count >= minMessages && units + nextUnits > unitBudget) break
    start -= 1
    count += 1
    units += nextUnits
  }

  return start
}

/** The end of the rows from `start` that fit the budget, at least one more where there is one. */
export function findRenderWindowEnd(messages, start, { unitBudget, messageLimit }) {
  let end = Math.max(0, start)
  let units = 0
  while (end < messages.length && end - start < messageLimit) {
    units += messageRenderUnits(messages[end])
    if (end > start && units > unitBudget) break
    end += 1
  }
  return end
}

export function isTailRenderBudgetFull(messages) {
  if (findRenderWindowStart(messages) > 0 || messages.length >= CHAT_RENDER_MESSAGE_LIMIT)
    return true
  return (
    messages.length >= CHAT_RENDER_MIN_MESSAGES &&
    messages.reduce((units, message) => units + messageRenderUnits(message), 0) >=
      CHAT_RENDER_UNIT_BUDGET
  )
}

// A projected row's stable semantic anchor. The window boundary is keyed
// by a physical record identity (``_historyKeys``), not the positional
// ``id``, so a row whose id changes when older text/tool events merge in
// still resolves to the same DOM position after a page materializes.
export function semanticKey(message) {
  if (!message) return null
  if (Array.isArray(message._historyKeys) && message._historyKeys.length) {
    return String(message._historyKeys[0])
  }
  if (Array.isArray(message._historyKey) && message._historyKey.length) {
    return String(message._historyKey[0])
  }
  return message.id != null ? String(message.id) : null
}

// Resolve a semantic key to the current array index. A row is found by
// exact ``id`` match OR by key containment (a merged row whose
// ``_historyKeys`` include the recorded boundary key).
export function indexOfSemanticKey(messages, key) {
  if (key == null) return -1
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message?.id === key) return i
    const keys = Array.isArray(message?._historyKeys)
      ? message._historyKeys
      : Array.isArray(message?._historyKey)
        ? message._historyKey
        : []
    if (keys.includes(key)) return i
  }
  return -1
}

/** `rows` to search through without following each row: what is reactive follows only which rows there are. */
function plainRows(rows) {
  rows.findIndex(() => true)
  return toRaw(rows)
}

// Per-conversation view state kept with the chat store rather than the
// mounted panel: switching session tabs unmounts the panel while the
// scoped store, and the conversation in it, stays alive.
const viewStates = new WeakMap()

/**
 * For one chat store, by scroll key: scroll offsets, history-window anchors and the row a
 * reader was at; `slowSteps` counts how often this computer took long to mount rows.
 */
export function chatViewState(chat) {
  const key = toRaw(chat)
  let state = viewStates.get(key)
  if (!state)
    viewStates.set(
      key,
      (state = {
        scrollPositions: new Map(),
        windowStarts: new Map(),
        places: new Map(),
        slowSteps: 0,
      }),
    )
  return state
}

/** `tail` is how much of the end is mounted at first (`unitBudget`, `messageLimit`). */
export function useChatRenderWindow(
  messages,
  getScopeKey,
  windowStarts = new Map(),
  tail = { unitBudget: CHAT_RENDER_UNIT_BUDGET, messageLimit: CHAT_RENDER_MESSAGE_LIMIT },
) {
  const activeAnchorId = ref(null)
  // The last mounted row of a history window; null up to the end of the conversation.
  const activeEndId = ref(null)
  const tailMinimum = ref(CHAT_RENDER_MIN_MESSAGES)
  const tailWindowStart = computed(() =>
    findRenderWindowStart(messages.value, messages.value.length, {
      unitBudget: tail.unitBudget,
      messageLimit: Math.max(tail.messageLimit, tailMinimum.value),
      minMessages: tailMinimum.value,
    }),
  )

  /** Mount more rows at the tail whatever their render units; a scope change undoes it. */
  function growTail(count = 10) {
    tailMinimum.value = messages.value.length - tailWindowStart.value + count
  }

  // Resolve an anchor to a row index. The anchor is a stable semantic key
  // (a physical ``_history_key``) so a row that survives page-boundary
  // merging or cross-page duplicate collapse is still found by key
  // containment, even when its generated ``id`` changed. Falls back to the
  // legacy stable ``id`` match for rows without a physical key.
  function findAnchorIndex(anchor) {
    if (anchor == null) return -1
    const list = plainRows(messages.value)
    const byId = list.findIndex((message) => message.id === anchor)
    if (byId >= 0) return byId
    return list.findIndex((message) => {
      const keys = Array.isArray(message?._historyKeys)
        ? message._historyKeys
        : Array.isArray(message?._historyKey)
          ? message._historyKey
          : []
      return keys.includes(anchor)
    })
  }

  function rowAnchorKey(message) {
    return semanticKey(message)
  }

  function leaveHistory(key = getScopeKey()) {
    activeAnchorId.value = null
    activeEndId.value = null
    if (key) windowStarts.delete(key)
  }

  const windowStart = computed(() => {
    if (!activeAnchorId.value) return tailWindowStart.value
    const index = findAnchorIndex(activeAnchorId.value)
    if (index < 0) {
      leaveHistory()
      return tailWindowStart.value
    }
    return index
  })
  const windowEnd = computed(() => {
    const length = messages.value.length
    if (activeAnchorId.value == null || activeEndId.value == null) return length
    const index = findAnchorIndex(activeEndId.value)
    return index < windowStart.value ? length : index + 1
  })
  const windowMessages = computed(() => messages.value.slice(windowStart.value, windowEnd.value))
  const isHistoryMode = computed(() => activeAnchorId.value != null)

  function enterHistoryAt(index) {
    const message = messages.value[index]
    const anchor = rowAnchorKey(message)
    if (!anchor) {
      leaveHistory()
      return
    }
    activeAnchorId.value = anchor
    const key = getScopeKey()
    if (key) windowStarts.set(key, anchor)
  }

  /** Mount the rows from `start` to before `end` and no others. */
  function showRows(start, end) {
    enterHistoryAt(start)
    const last = end < messages.value.length ? messages.value[end - 1] : null
    activeEndId.value = last ? rowAnchorKey(last) : null
  }

  function expandHistory(step = {}) {
    enterHistoryAt(findRenderWindowStart(messages.value, windowStart.value, step))
  }

  function restoreHistory(key = getScopeKey()) {
    tailMinimum.value = CHAT_RENDER_MIN_MESSAGES
    activeEndId.value = null
    const anchor = windowStarts.get(key)
    if (!anchor) {
      activeAnchorId.value = null
      return false
    }
    if (findAnchorIndex(anchor) < 0) {
      windowStarts.delete(key)
      activeAnchorId.value = null
      return false
    }
    activeAnchorId.value = anchor
    return true
  }

  return {
    enterHistoryAt,
    expandHistory,
    growTail,
    isHistoryMode,
    leaveHistory,
    restoreHistory,
    showRows,
    windowEnd,
    windowMessages,
    windowStart,
  }
}
