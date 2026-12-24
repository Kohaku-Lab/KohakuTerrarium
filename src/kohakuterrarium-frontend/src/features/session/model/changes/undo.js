/**
 * Which file changes of a session's creatures are taken back, and taking them back
 * or making them again. One for a session (`ctx.undo`); the server keeps the list.
 */

import { reactive, ref, watch } from "vue"

import { madeText, placeKey, placesOf } from "@/features/chat/tools/change/changeHunks"
import { creaturePlace } from "@/features/session/model/files/reference/creaturePlace"
import { fullPath, pathKey } from "@/features/session/touch/files/changes"
import { terrariumAPI } from "@/platform/api/api"

const sameFile = (one, other) => pathKey(fullPath("", one)) === pathKey(fullPath("", other))

export function createUndo({ instance, chat, sessionId }) {
  const undone = reactive({})
  const asked = new Set()
  // Creatures that did not answer, as while their machine is away.
  const missed = new Set()
  // Counts what was taken back or made again here.
  const times = ref(0)

  /** Whether the session runs, which taking back needs. */
  function runs() {
    const session = instance.value
    return !!session && session.state !== "paused" && session.is_live !== false
  }

  /** Learn once per session what of `creature` is taken back. */
  async function follow(creature) {
    const session = sessionId.value
    const key = `${session}\u0000${creature}`
    if (!creature || asked.has(key) || !runs()) return
    asked.add(key)
    try {
      const keys = await terrariumAPI.getUndone(session, creature)
      if (sessionId.value === session) undone[creature] = { ...asSet(keys), ...undone[creature] }
    } catch {
      asked.delete(key)
      missed.add(creature)
    }
  }
  watch(
    () => [chat.awayMachine, chat.awayByTab],
    () => {
      const again = [...missed]
      missed.clear()
      again.forEach(follow)
    },
  )
  const asSet = (keys) => Object.fromEntries(keys.map((key) => [key, true]))

  const isUndone = (creature, change, n) => !!undone[creature]?.[placeKey(change, n)]

  /** The unsaved texts of `editor` for the files of `items`, by the path a change has. */
  function unsavedOf(editor, items, node) {
    const found = {}
    for (const { change } of items) {
      const path = editor.openFilePaths.find((open) => sameFile(open, change.path))
      const file = path && editor.openFiles[path]
      if (file?.dirty && file.node === node)
        found[change.path] = { path, file, revision: file.revision, text: file.content }
    }
    return found
  }

  /**
   * Take the places of `items` (`{change, call, only?}`, oldest first) back, or make
   * them `again`; those that are so already are left out. Open files of `editor`
   * follow. Answers `{done, refused}`.
   */
  async function run(creature, items, { again = false, editor }) {
    const { node } = creaturePlace({ instance, chat }, creature)
    const wanted = items
      .map(({ change, call, only }) => ({
        ...change,
        ...(change.made ? { made: { ...change.made, text: again ? madeText(call) : null } } : {}),
        only: placesOf(change).filter(
          (n) => (!only || only.includes(n)) && isUndone(creature, change, n) === again,
        ),
      }))
      .filter((change) => change.lost || change.only.length)
    if (!wanted.length) return { done: [], refused: [] }
    const unsaved = unsavedOf(editor, items, node)
    const texts = Object.fromEntries(Object.entries(unsaved).map(([path, one]) => [path, one.text]))
    const answer = await terrariumAPI.undoChanges(sessionId.value, creature, {
      changes: wanted,
      again,
      texts,
    })
    const now = { ...undone[creature] }
    for (const key of answer.done) {
      if (again) delete now[key]
      else now[key] = true
    }
    undone[creature] = now
    const deleted = wanted.filter(
      (change) => change.made && !again && answer.done.includes(placeKey(change, 0)),
    )
    for (const { path } of deleted) {
      const open = editor.openFilePaths.find((one) => sameFile(one, path))
      if (open && !editor.openFiles[open].dirty) editor.closeFile(open)
    }
    await Promise.all(
      editor.openFilePaths
        .filter((open) => wanted.some((change) => sameFile(open, change.path)))
        .map((open) => {
          const [name, kept] = Object.entries(unsaved).find(([, one]) => one.path === open) || []
          return editor.afterUndo(open, kept && { ...kept, text: answer.texts[name] })
        }),
    )
    if (wanted.some((change) => change.made)) void editor.refreshTree()
    times.value += 1
    return answer
  }

  return { runs, follow, isUndone, run, times }
}
