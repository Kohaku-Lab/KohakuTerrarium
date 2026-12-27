/** The changes a conversation holds: whose they are, in which files, and by which turn. Pure functions. */

import { changeCounts } from "@/features/chat/tools/change/changeHunks"
import { wasRefused } from "@/features/chat/tools/callEnd"
import { startsTurn } from "@/features/chat/message/answers"
import { fullPath, pathKey } from "@/features/files/paths"
import { toolCommand } from "@/features/chat/changes/touchedFiles"

const COMMANDS = new Set(["bash", "python"])

function eachCall(messages, take) {
  const visit = (part) => {
    take(part)
    for (const child of part.children || []) visit(child)
  }
  for (const message of messages || [])
    for (const part of message?.parts || []) if (part?.type === "tool") visit(part)
}

/** `{change, call}` of every call that changed a file, oldest first. */
export function changesOf(messages) {
  const found = []
  eachCall(messages, (call) => {
    const change = call.resultMeta?.change
    if (change?.id && change.path) found.push({ change, call })
  })
  return found
}

/** The messages of the turn that ends at `index`. */
function turnAt(messages, index) {
  let start = index
  while (start > 0 && !startsTurn(messages[start])) start -= 1
  return messages.slice(start, index + 1)
}

/** `turnAt` that gives the same array for a turn as long as its messages are the same. */
export function keptTurns() {
  const known = new WeakMap()
  return (messages, index) => {
    const turn = turnAt(messages, index)
    const before = known.get(turn.at(-1))
    if (before?.length === turn.length && before.every((one, at) => one === turn[at])) return before
    known.set(turn.at(-1), turn)
    return turn
  }
}

/**
 * What the turn that ends at `index` changed: `files`, last changed first, each
 * `{path, items, counts}`, and `commands`, the first lines of the commands it ran,
 * whose changes are not known; one that only read is left out. The counts leave out what `isUndone(change, n)`.
 */
export function turnChanges(messages, index, isUndone) {
  const turn = turnAt(messages, index)
  const files = new Map()
  for (const item of changesOf(turn)) {
    const path = fullPath("", item.change.path)
    const key = pathKey(path)
    const file = files.get(key) || { path, items: [], counts: { added: 0, removed: 0 } }
    const { added, removed } = changeCounts(item.change, isUndone)
    file.items.push(item)
    file.counts = { added: file.counts.added + added, removed: file.counts.removed + removed }
    files.delete(key)
    files.set(key, file)
  }
  const commands = []
  eachCall(turn, (call) => {
    if (!COMMANDS.has(call.name) || call.resultMeta?.only_reads || wasRefused(call.result)) return
    const said = toolCommand(call) || call.name
    if (!commands.includes(said)) commands.push(said)
  })
  return { files: [...files.values()].reverse(), commands }
}
