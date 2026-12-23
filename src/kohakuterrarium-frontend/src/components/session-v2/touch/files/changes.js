/**
 * The files of a session for the phone: what differs from the last commit in
 * the folders its creatures work in, joined with what the creatures wrote in
 * the conversations the chat store holds. Pure functions.
 *
 * A file is `{ key, path, root, creature, name, folder, status, added, removed,
 * who, note }`: `path` is absolute, `who` names the creatures that wrote it and
 * `creature` the one through which the server reads it. `status` is the
 * server's, or "written" when there is no difference to show.
 */

import { parsePatch, replacementHunk } from "@/components/common/diff/diffLines"
import { creatureNameFor } from "@/components/session-v2/model/creatureKeys"
import { toolPath } from "@/components/session-v2/model/workspace/touchedFiles"

const WRITE_TOOLS = new Set(["write", "edit", "multi_edit"])
const ABSOLUTE = /^(?:[\\/]|[A-Za-z]:[\\/])/

/** `path` as seen from the folder `base`: absolute, "/" between parts, no "." or "..". */
export function fullPath(base, path) {
  const text = (ABSOLUTE.test(path) || !base ? path : `${base}/${path}`).replace(/\\/g, "/")
  const lead = /^\/{0,2}/.exec(text)[0]
  const parts = []
  for (const part of text.slice(lead.length).split("/")) {
    if (part === "..") parts.pop()
    else if (part && part !== ".") parts.push(part)
  }
  return lead + parts.join("/")
}

/** Equal for two spellings of one file; Windows paths compare without case. */
export function pathKey(path) {
  return /^(?:[A-Za-z]:|\/\/)/.test(path) ? path.toLowerCase() : path
}

/** `path` below the folder `base`, or `path` itself when it is elsewhere. */
export function pathBelow(base, path) {
  const root = base && `${fullPath("", base).replace(/\/$/, "")}/`
  return root && pathKey(path).startsWith(pathKey(root)) ? path.slice(root.length) : path
}

const nameOf = (path) => path.slice(path.lastIndexOf("/") + 1)
const folderOf = (path) => path.slice(0, Math.max(0, path.lastIndexOf("/")))

/** The distinct folders the creatures work in: `{ pwd, node, creature, creatures }`. */
export function workFolders(instance) {
  const folders = new Map()
  for (const creature of instance?.creatures || []) {
    const pwd = creature.pwd || instance.pwd || ""
    const node = creature.home_node || "_host"
    const key = `${node}\u0000${pathKey(fullPath("", pwd))}`
    const folder = folders.get(key)
    if (folder) folder.creatures.push(creature.name)
    else folders.set(key, { pwd, node, creature: creature.name, creatures: [creature.name] })
  }
  return [...folders.values()]
}

function writesIn(messages, take) {
  const visit = (part) => {
    if (WRITE_TOOLS.has(part?.name) && part.status === "done" && !part.error) {
      const path = toolPath(part)
      if (path) take(path, part)
    }
    for (const child of part?.children || []) visit(child)
  }
  for (const message of messages || [])
    for (const part of message?.parts || []) if (part?.type === "tool") visit(part)
}

/** What was written, by path key: `{ path, who, calls }` in the order of the last write. */
export function writtenFiles(chat, instance) {
  const files = new Map()
  for (const [tab, messages] of Object.entries(chat.messagesByTab || {})) {
    if (tab.startsWith("ch:")) continue
    const name = creatureNameFor(tab, chat._rootSourceName)
    const creature = (instance?.creatures || []).find((c) => c.name === name)
    writesIn(messages, (named, call) => {
      const path = fullPath(creature?.pwd || instance?.pwd || "", named)
      const key = pathKey(path)
      const file = files.get(key) || { path, who: [], calls: [] }
      if (!file.who.includes(name)) file.who.push(name)
      file.calls.push(call)
      files.delete(key)
      files.set(key, file)
    })
  }
  return files
}

const BOUNDARIES = new Set(["user", "trigger"])
const startsTurn = (message) => BOUNDARIES.has(message?.role) && !message.injectedMidTurn

/** Whether the message at `index` is the last answer of a turn that has ended. */
export function endsTurn(messages, index, busy) {
  if (messages[index]?.role !== "assistant") return false
  for (let i = index + 1; i < messages.length; i++) {
    if (startsTurn(messages[i])) return true
    if (messages[i].role === "assistant") return false
  }
  return !busy
}

/** Paths written in the turn that ends at `index`, last written first. */
export function turnPaths(messages, index, base) {
  let start = index
  while (start > 0 && !startsTurn(messages[start])) start -= 1
  const paths = new Map()
  writesIn(messages.slice(start, index + 1), (named) => {
    const path = fullPath(base, named)
    paths.delete(pathKey(path))
    paths.set(pathKey(path), path)
  })
  return [...paths.values()].reverse()
}

function fileRow(path, base, extra) {
  const shown = pathBelow(base, path)
  return {
    key: pathKey(path),
    path,
    name: nameOf(path),
    folder: folderOf(shown),
    added: null,
    removed: null,
    who: [],
    ...extra,
  }
}

/** Rows of one work folder: `{ here, other }`, what its creatures wrote and the rest. */
export function folderRows(folder, changes, written) {
  const mine = new Map(
    [...written].filter(([, file]) => file.who.some((name) => folder.creatures.includes(name))),
  )
  const here = []
  const other = []
  const listed = new Map()
  const root = changes?.root || ""
  for (const file of changes?.files || []) {
    const path = fullPath(root, file.path)
    const row = fileRow(path, root, {
      root,
      creature: folder.creature,
      status: file.status,
      added: file.added,
      removed: file.removed,
      readable: file.readable !== false,
      who: written.get(pathKey(path))?.who || [],
    })
    listed.set(row.key, row)
    if (!mine.has(row.key)) other.push(row)
  }
  for (const [key, file] of [...mine].reverse())
    here.push(
      listed.get(key) ||
        fileRow(file.path, root || folder.pwd, {
          root,
          creature: folder.creature,
          status: "written",
          readable: true,
          who: file.who,
        }),
    )
  return { here, other }
}

/** The changes of a file as its writing calls tell them, oldest first; each names its tool. */
export function callHunks(calls) {
  return (calls || []).flatMap((call) =>
    hunksOf(call)
      .filter(Boolean)
      .map((hunk) => ({ ...hunk, header: hunk.header || call.name })),
  )
}

function hunksOf(call) {
  const args = argsOf(call)
  if (args.diff) return parsePatch(args.diff)
  if (call.name === "write") return [replacementHunk("", args.content)]
  const edits = Array.isArray(args.edits) ? args.edits : [args]
  return edits.map((edit) =>
    replacementHunk(edit.old ?? edit.old_string, edit.new ?? edit.new_string),
  )
}

function argsOf(call) {
  if (typeof call.args !== "string") return call.args || {}
  try {
    return JSON.parse(call.args) || {}
  } catch {
    return {}
  }
}
