/** What a creature passed on by wire and another machine has not got yet, by the row that says it. */

/**
 * For each row of a chat the machines that miss its text: `Map(row id -> [machine])`, "" for a
 * team that is just coming back. `outputs` are `[{turn, to, machine}]` as the server gives them.
 */
export function waitsByRow(rows, outputs) {
  const found = new Map()
  if (!outputs?.length) return found
  const answers = (rows || []).filter((row) => row.role === "assistant")
  for (const { turn, machine } of outputs) {
    const own = answers.findLast((row) => row.turnIndex === turn)
    const row = own || (answers.at(-1)?.turnIndex == null ? answers.at(-1) : null)
    if (!row) continue
    const machines = found.get(row.id) || []
    if (!machines.includes(machine)) found.set(row.id, [...machines, machine])
  }
  return found
}
