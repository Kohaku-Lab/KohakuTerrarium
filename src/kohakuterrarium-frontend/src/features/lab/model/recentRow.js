/**
 * What stands below the label of a saved session in the lab and on a phone: its summary
 * where the user gave it a name, else what was asked in it, "" when the label says it.
 * Takes a `historyRow` and is pure.
 */
export function recentUnder(row) {
  return (row.line === row.summary && row.summary) || row.asked
}
