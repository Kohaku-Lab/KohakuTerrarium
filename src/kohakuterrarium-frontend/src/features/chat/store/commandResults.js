/**
 * Whether a slash line runs over the command endpoint instead of the chat.
 * `target` is what `prepareSlashSend` found; /goal needs no inventory.
 */
export function runsAsCommand(parsed, target) {
  if (!parsed) return false
  if (parsed.command === "btw") return true
  if (!target) return parsed.command === "goal"
  return target.type === "command" && target.name.toLowerCase() === parsed.command
}

function _selectionEntries(selection) {
  if (selection == null) return null
  if (selection instanceof Map) return [...selection.entries()]
  if (Array.isArray(selection)) return selection
  if (typeof selection === "object") return Object.entries(selection)
  return []
}

export function normalizeCommandResultBranchSelection(selection) {
  const entries = _selectionEntries(selection)
  if (entries == null) return null
  return entries
    .map(([turn, branch]) => [Number(turn), Number(branch)])
    .filter(([turn, branch]) => Number.isFinite(turn) && Number.isFinite(branch))
    .sort(([leftTurn, leftBranch], [rightTurn, rightBranch]) => {
      if (leftTurn !== rightTurn) return leftTurn - rightTurn
      return leftBranch - rightBranch
    })
}

export function commandResultViewKey(selection) {
  const normalized = normalizeCommandResultBranchSelection(selection)
  return normalized == null ? "__unknown__" : JSON.stringify(normalized)
}

function _branchSelectionsAreCompatible(dispatchSelection, currentSelection) {
  const dispatch = normalizeCommandResultBranchSelection(dispatchSelection)
  const current = normalizeCommandResultBranchSelection(currentSelection)
  if (dispatch == null || current == null) return true

  const currentByTurn = new Map(current)
  for (const [turn, branch] of dispatch) {
    if (currentByTurn.has(turn) && currentByTurn.get(turn) !== branch) return false
  }
  return true
}

function _adoptKnownSelection(target, currentSelection, key = "branchSelection") {
  if (!target || target[key] != null || currentSelection == null) return
  target[key] = normalizeCommandResultBranchSelection(currentSelection)
}

export function adoptLocalCommandResultSelections(pending, commandResults, currentSelection) {
  const normalizedCurrent = normalizeCommandResultBranchSelection(currentSelection)
  if (normalizedCurrent == null) return

  for (const context of pending || []) {
    _adoptKnownSelection(context, normalizedCurrent)
    const result = (commandResults || []).find(
      (candidate) => candidate._dispatchSeq === context.dispatchSeq,
    )
    _adoptKnownSelection(result, context.branchSelection, "_branchSelection")
  }
}

/** Whether a row is an answer that only this page knows, not one read from the log. */
export const isLocalAnswer = (row) => row?.role === "command_result" && !row.logged

/** The answer a command was given, as the log keeps it in `evt`. */
export function loggedAnswer(evt, id) {
  const said = evt.detail || ""
  const failed = evt.type === "activity:command_error"
  return {
    id,
    role: "command_result",
    logged: true,
    answerId: evt.answer_id || "",
    command: evt.command || "",
    content: failed ? "" : said,
    error: failed ? said : "",
    data: evt.shown || null,
    timestamp: "",
  }
}

/** `events` with every answer before what its command did, which it was logged after. */
export function inOrderGiven(events) {
  if (!events.some((evt) => evt.given_at)) return events
  const shown = []
  for (const evt of events) {
    let at = shown.length
    if (evt.given_at) while (at && (shown[at - 1].ts || 0) >= evt.given_at) at -= 1
    shown.splice(at, 0, evt)
  }
  return shown
}

/** Where in `rows` an answer given at `givenAt` belongs: before what came of its command (`began`). */
export function placeGiven(rows, givenAt) {
  let at = rows.length
  if (givenAt) while (at && rows[at - 1].began >= givenAt) at -= 1
  return at
}

/** The `results` that no row of the log tells; the row that tells one goes on under its id. */
function notLogged(rows, results) {
  const logged = new Map(
    rows.filter((row) => row?.logged && row.answerId).map((row) => [row.answerId, row]),
  )
  return results.filter((result) => {
    const row = logged.get(result.answerId)
    if (row) row.id = result.id
    return !row
  })
}

/** The turn `row` belongs to; what came from another creature counts the turns of that one. */
const turnOf = (row) => (["user", "assistant"].includes(row?.role) && row.turnIndex) || 0

/** The turn after which, or in which, something is said below `messages` now. */
function turnNow(messages, selection) {
  const known = messages.findLastIndex(turnOf)
  const turn = Math.max(lastTurnOf(selection), turnOf(messages[known]))
  // A message that was just sent has no number yet.
  return turn + messages.slice(known + 1).filter((row) => row.role === "user").length
}

const lastTurnOf = (selection) =>
  Math.max(0, ...(normalizeCommandResultBranchSelection(selection) || []).map(([turn]) => turn))

/**
 * The places in `rows` where an answer given in `turn` can stand: from its first row to the first
 * of a later turn. Null when `rows`, of which only the newest may be loaded, begin later.
 */
function placesIn(rows, turn) {
  const first = rows.find((row) => turnOf(row))
  if (first && turnOf(first) > Math.max(turn, 1)) return null
  const until = rows.findIndex((row) => turnOf(row) > turn)
  const from = rows.findIndex((row) => turnOf(row) && turnOf(row) >= turn)
  return [Math.max(from, 0), until < 0 ? rows.length : until]
}

export function mergeLocalCommandResults(messages, commandResults, currentSelection = null) {
  const canonical = Array.isArray(messages) ? messages : []
  if (!commandResults?.length) return [...canonical]

  const normalizedCurrent = normalizeCommandResultBranchSelection(currentSelection)
  const viewKey = commandResultViewKey(normalizedCurrent)
  const buckets = Array.from({ length: canonical.length + 1 }, () => [])
  for (const result of notLogged(canonical, commandResults)) {
    _adoptKnownSelection(result, normalizedCurrent, "_branchSelection")
    if (!_branchSelectionsAreCompatible(result?._branchSelection, normalizedCurrent)) continue

    const viewAnchors = result?._anchorIndexesByView || {}
    const viewAnchor = viewAnchors[viewKey]
    const beforeMessageId = result?._beforeMessageId
    const beforeEventId = result?._beforeEventId
    const beforeIndex =
      beforeMessageId || beforeEventId
        ? canonical.findIndex(
            (message) =>
              (beforeMessageId && message?.id === beforeMessageId) ||
              (beforeEventId &&
                (message?.eventId === beforeEventId || message?.id === beforeEventId)),
          )
        : -1
    const rawAnchor =
      beforeIndex >= 0
        ? beforeIndex
        : Number.isInteger(viewAnchor)
          ? viewAnchor
          : Number.isInteger(result?._anchorIndex)
            ? result._anchorIndex
            : canonical.length
    // As long as the history is being read, its turns are not known.
    if (normalizedCurrent != null) result._turn ??= turnNow(canonical, normalizedCurrent)
    const isPlaced = beforeIndex >= 0 || !Number.isInteger(result._turn)
    const places = isPlaced ? [0, canonical.length] : placesIn(canonical, result._turn)
    if (!places) continue
    const [from, until] = places
    const anchor = Math.max(from, Math.min(rawAnchor, until))
    if (normalizedCurrent != null) {
      result._anchorIndexesByView = { ...viewAnchors, [viewKey]: anchor }
    }
    buckets[anchor].push(result)
  }
  for (const bucket of buckets) {
    bucket.sort(
      (left, right) =>
        (Number.isInteger(left?._dispatchSeq) ? left._dispatchSeq : Number.MAX_SAFE_INTEGER) -
        (Number.isInteger(right?._dispatchSeq) ? right._dispatchSeq : Number.MAX_SAFE_INTEGER),
    )
  }

  const merged = []
  for (let index = 0; index <= canonical.length; index += 1) {
    if (index > 0) merged.push(canonical[index - 1])
    merged.push(...buckets[index])
  }
  return merged
}

export function captureLocalCommandResultContext(messages, eventsKnown, branchSelection) {
  const rows = (messages || []).filter((message) => !isLocalAnswer(message))
  return {
    branchSelection: eventsKnown ? normalizeCommandResultBranchSelection(branchSelection) : null,
    anchorIndex: eventsKnown ? rows.length : null,
    turn: eventsKnown ? turnNow(rows, branchSelection) : null,
  }
}

export function registerLocalCommandResultContext(snapshot, dispatchSeq) {
  return {
    ...snapshot,
    dispatchSeq,
    beforeMessageId: null,
    beforeEventId: null,
  }
}

export function releaseLocalCommandResultContext(pending, context) {
  if (!pending?.length || !context) return pending || []
  const dispatchSeq = context.dispatchSeq
  return pending.filter(
    (candidate) =>
      candidate !== context &&
      (!Number.isInteger(dispatchSeq) || candidate.dispatchSeq !== dispatchSeq),
  )
}

export function bindLocalCommandResultContexts(pending, commandResults, message, currentSelection) {
  if (!pending?.length) return []
  const normalizedCurrent = normalizeCommandResultBranchSelection(currentSelection)

  for (const context of pending) {
    if (context.beforeMessageId || context.beforeEventId) continue
    _adoptKnownSelection(context, normalizedCurrent)
    if (!_branchSelectionsAreCompatible(context.branchSelection, normalizedCurrent)) continue

    context.beforeMessageId = message.id || null
    context.beforeEventId = message.eventId
    const commandResult = (commandResults || []).find(
      (result) => result._dispatchSeq === context.dispatchSeq,
    )
    if (commandResult) {
      _adoptKnownSelection(commandResult, context.branchSelection, "_branchSelection")
      commandResult._beforeMessageId = context.beforeMessageId
      commandResult._beforeEventId = context.beforeEventId
    }
  }

  return pending.filter(
    (context) => !context.resultAdded || (!context.beforeMessageId && !context.beforeEventId),
  )
}

export function buildLocalCommandResultMessage({ id, commandText, response, context, timestamp }) {
  const anchorIndex = Number.isInteger(context?.anchorIndex) ? context.anchorIndex : null
  const branchSelection = normalizeCommandResultBranchSelection(context?.branchSelection)
  return {
    id,
    role: "command_result",
    command: commandText,
    content: response?.output || "",
    error: response?.error || "",
    answerId: response?.answer_id || "",
    data: response?.data || null,
    timestamp,
    _anchorIndex: anchorIndex,
    _turn: context?.turn ?? null,
    _beforeMessageId: context?.beforeMessageId || null,
    _beforeEventId: context?.beforeEventId || null,
    _dispatchSeq: Number.isInteger(context?.dispatchSeq) ? context.dispatchSeq : null,
    _branchSelection: branchSelection,
    _anchorIndexesByView:
      Number.isInteger(anchorIndex) && branchSelection != null
        ? { [commandResultViewKey(branchSelection)]: anchorIndex }
        : {},
  }
}
