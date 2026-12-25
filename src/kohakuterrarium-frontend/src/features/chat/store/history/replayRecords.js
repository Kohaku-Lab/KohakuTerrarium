/**
 * Work on recorded events that a replay repeats for every loaded event.
 *
 * ``parent_branch_path`` names every earlier turn, so each helper here walks a
 * path once per path rather than once per event.
 */

const _pairsOf = new WeakMap()
let _latestPairs = []

function _samePairs(raw, pairs) {
  if (raw.length !== pairs.length) return false
  for (let i = 0; i < raw.length; i++) {
    const item = raw[i]
    const pair = pairs[i]
    if (!Array.isArray(item) || item.length !== 2) return false
    if (item[0] !== pair[0] || item[1] !== pair[1]) return false
  }
  return true
}

/** The ``[turn, branch]`` pairs of a recorded path; neighbours with equal paths share one list. */
export function branchPathPairs(raw) {
  if (!Array.isArray(raw)) return []
  const known = _pairsOf.get(raw)
  if (known) return known
  let pairs = _latestPairs
  if (!_samePairs(raw, pairs)) {
    pairs = []
    for (const item of raw) {
      if (Array.isArray(item) && item.length === 2) {
        const [turn, branch] = item
        if (typeof turn === "number" && typeof branch === "number") pairs.push([turn, branch])
      }
    }
    _latestPairs = pairs
  }
  _pairsOf.set(raw, pairs)
  return pairs
}

export function pathMatches(path, selected, beforeTurn = Infinity) {
  for (const [t, b] of path) {
    if (t < beforeTurn && selected.has(t) && selected.get(t) !== b) return false
  }
  return true
}

/** ``pathMatches`` against one unchanging selection, answered once per path and turn. */
export function pathMatcher(selected) {
  const answers = new Map()
  return (path, beforeTurn) => {
    if (!path.length) return true
    let byTurn = answers.get(path)
    if (!byTurn) answers.set(path, (byTurn = new Map()))
    let answer = byTurn.get(beforeTurn)
    if (answer === undefined) {
      answer = pathMatches(path, selected, beforeTurn)
      byTurn.set(beforeTurn, answer)
    }
    return answer
  }
}

function _stableStringify(value) {
  if (Array.isArray(value)) return `[${value.map((item) => _stableStringify(item)).join(",")}]`
  if (value && typeof value === "object") {
    return `{${Object.keys(value)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${_stableStringify(value[key])}`)
      .join(",")}}`
  }
  return JSON.stringify(value)
}

/** The job a recorded event is about; empty for one that is about none. */
export function jobOf(event) {
  return event.call_id || event.job_id || ""
}

/** Fields that identify a stored row rather than what it records. */
const _ROW_FIELDS = new Set(["event_id", "ts"])

function _isPlain(value) {
  return typeof value === "string" || typeof value === "boolean" || Number.isFinite(value)
}

function _signature(event) {
  const { event_id: _id, ts: _ts, ...recorded } = event
  return _stableStringify(recorded)
}

/** Whether two events record the same thing in two stored rows. */
export function recordSameThing(one, other) {
  let fields = 0
  for (const key of Object.keys(other)) {
    if (_ROW_FIELDS.has(key)) continue
    fields += 1
    if (!Object.hasOwn(one, key)) return false
    const a = one[key]
    const b = other[key]
    if (a !== b && _isPlain(a) && _isPlain(b)) return false
  }
  for (const key of Object.keys(one)) if (!_ROW_FIELDS.has(key)) fields -= 1
  return fields === 0 && _signature(one) === _signature(other)
}
