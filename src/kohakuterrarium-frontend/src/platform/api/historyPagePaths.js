// The longest path of the pages read so far.
let longest = []

/** `pairs`, which begin at `start` of a path, each as the object the longest path has for it. */
function shared(pairs, start) {
  return pairs.map((pair, i) => {
    const known = longest[start + i]
    return known && known[0] === pair[0] && known[1] === pair[1] ? known : pair
  })
}

/**
 * Give the events of a history page their branch paths back.
 *
 * A page asked for with `shared_paths` lists its distinct paths once, in
 * `history_page.branch_paths`: `[kept, added]` is the first `kept` pairs of the
 * path before it, then `added`. An event names its path by position. Events of
 * one path get the same array, and paths share the pairs they have in common, those
 * of an earlier page too. Any other page is returned as it is.
 */
export function withBranchPaths(payload) {
  const table = payload?.history_page?.branch_paths
  if (!Array.isArray(table)) return payload
  let previous = []
  const paths = table.map(([kept, added]) => {
    previous = previous.slice(0, kept).concat(shared(added, kept))
    if (previous.length > longest.length) longest = previous
    return previous
  })
  const events = payload.events.map(({ parent_branch_path_ref: ref, ...event }) =>
    ref == null ? event : { ...event, parent_branch_path: paths[ref] },
  )
  const { branch_paths: _table, ...history_page } = payload.history_page
  return { ...payload, events, history_page }
}
