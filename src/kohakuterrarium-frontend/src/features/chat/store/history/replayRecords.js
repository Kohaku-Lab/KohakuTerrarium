/**
 * Work on recorded events that a replay repeats for every loaded event.
 *
 * ``parent_branch_path`` names every earlier turn, so each helper here walks a
 * path once per path rather than once per event. The path of a turn mostly is that of
 * the turn before and one more pair: this is noted when it is first read, and whoever
 * knows about the shorter one looks at the new pair only.
 */

const _pairsOf = new WeakMap()
// Of a list of pairs: its number, that of the list it goes on from (0 for none), and how much of it is that list.
const _growth = new WeakMap()
let _lastNumber = 0
let _latestPairs = []

/** How many pairs both lists begin with. */
function _sharedPairs(raw, pairs) {
  const most = Math.min(raw.length, pairs.length)
  for (let i = 0; i < most; i++) {
    const item = raw[i]
    const pair = pairs[i]
    if (!Array.isArray(item) || item.length !== 2) return i
    if (item[0] !== pair[0] || item[1] !== pair[1]) return i
  }
  return most
}

function _isPair(item) {
  return (
    Array.isArray(item) &&
    item.length === 2 &&
    typeof item[0] === "number" &&
    typeof item[1] === "number"
  )
}

/** The ``[turn, branch]`` pairs of a recorded path: the list itself when it holds nothing else. */
export function branchPathPairs(raw) {
  if (!Array.isArray(raw)) return []
  const known = _pairsOf.get(raw)
  if (known) return known
  let pairs = _latestPairs
  const shared = _sharedPairs(raw, pairs)
  if (shared !== raw.length || shared !== pairs.length) {
    const from = shared && shared === pairs.length ? _growth.get(pairs).number : 0
    pairs = raw.every(_isPair) ? raw : raw.filter(_isPair)
    _growth.set(pairs, { number: ++_lastNumber, from, shared: from ? shared : 0 })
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

/**
 * ``pathMatches`` for the paths of turns that are asked for in their order. ``selected`` may
 * gain turns meanwhile, each at or after the one asked for last, and never changes one it has.
 */
export function pathMatcher(selected) {
  // The paths that match whole, by their numbers.
  const matched = new Set()
  return (path, beforeTurn) => {
    if (!path.length) return true
    const known = _growth.get(path)
    if (known && matched.has(known.number)) return true
    const from = known && matched.has(known.from) ? known.shared : 0
    let whole = true
    for (let i = from; i < path.length; i++) {
      const [turn, branch] = path[i]
      if (turn >= beforeTurn) whole = false
      else if (selected.has(turn) && selected.get(turn) !== branch) return false
    }
    if (known && whole) matched.add(known.number)
    return true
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
