/**
 * How a recent saved session reads in the lab and on a phone: what it was about
 * (its summary) first; a name only where the user gave one. Without a summary the
 * name leads, and `row.asked` stands below it. Takes a `historyRow` and is pure.
 */

/** The row's headline: the summary, else the session's label. */
export function recentHeadline(row) {
  return row.summary || row.label
}

/** The title the user gave the session, when the headline is its summary; else "". */
export function recentTitle(row) {
  return row.summary && row.labelFrom === "title" ? row.label : ""
}
