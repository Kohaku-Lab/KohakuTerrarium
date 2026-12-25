const _pairs = new Map()

/** The one array that stands for this turn and branch in every path of every page. */
function onePair(pair) {
  const [turn, branch] = pair
  const key = `${turn}:${branch}`
  const known = _pairs.get(key)
  if (known) return known
  _pairs.set(key, pair)
  return pair
}

/**
 * Give the events of a history page their branch paths back.
 *
 * A page asked for with `shared_paths` lists its distinct paths once, in
 * `history_page.branch_paths`: `[kept, added]` is the first `kept` pairs of the
 * path before it, then `added`. An event names its path by position. Events of
 * one path get the same array, and paths share their pairs. Any other page is returned as it is.
 */
export function withBranchPaths(payload) {
  const table = payload?.history_page?.branch_paths
  if (!Array.isArray(table)) return payload
  let previous = []
  const paths = table.map(([kept, added]) => {
    previous = previous.slice(0, kept).concat(added.map(onePair))
    return previous
  })
  const events = payload.events.map(({ parent_branch_path_ref: ref, ...event }) =>
    ref == null ? event : { ...event, parent_branch_path: paths[ref] },
  )
  const { branch_paths: _table, ...history_page } = payload.history_page
  return { ...payload, events, history_page }
}
