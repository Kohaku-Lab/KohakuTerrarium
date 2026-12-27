/** The files a message can name after an `@`: those in use first, then any below the work folder. */

import { computed, onScopeDispose, shallowRef, toRaw } from "vue"

import { fileAttachment } from "@/features/files/reference/fileReference"
import { useEditorStore } from "@/features/editor/editor"
import { filesAt, THIS_SERVER } from "@/features/files/filesAt"
import { creaturePlace, namedFor } from "@/features/files/reference/creaturePlace"
import { writtenFiles } from "@/features/chat/changes/turnPaths"
import { fullPath, pathBelow, pathKey } from "@/features/files/paths"

const SETTLE_MS = 120
const SHOWN = 30
const IN_USE = 8

export function useNamedFiles(ctx, tabKey) {
  const editor = useEditorStore()
  const home = computed(() => ctx.instance.value?.home_node || THIS_SERVER)
  const place = computed(() => {
    const at = creaturePlace(ctx, tabKey.value)
    return { ...at, root: at.pwd || ctx.instance.value?.pwd || "" }
  })
  const inUse = shallowRef([])
  const found = shallowRef([])
  let timer = null
  let asked = 0
  let before = null

  function entry(path, changed = false) {
    const whole = fullPath("", path)
    const shown = pathBelow(place.value.root, whole)
    const at = shown.lastIndexOf("/")
    const [name, folder] = [shown.slice(at + 1), shown.slice(0, Math.max(at, 0))]
    return { key: pathKey(whole), path: whole, shown, name, folder, changed }
  }

  /** What the creatures wrote, the last first, then what is open in the workspace. */
  function filesInUse() {
    const { node } = place.value
    const instance = ctx.instance.value
    const nodeOf = (name) => {
      const creature = instance?.creatures?.find((c) => c.name === name)
      return creature?.files_node || creature?.home_node || home.value
    }
    const { _rootSourceName, messagesByTab } = ctx.chat
    const said = { _rootSourceName, messagesByTab: toRaw(messagesByTab) }
    const written = [...writtenFiles(said, instance).values()]
      .reverse()
      .filter((file) => file.who.some((name) => nodeOf(name) === node))
      .map((file) => entry(file.path, true))
    const opened = editor.openFilePaths
      .filter((path) => (editor.openFiles[path].node || THIS_SERVER) === node)
      .reverse()
      .map((path) => entry(path))
    return [...written, ...opened]
  }

  /** The typed word changed; `null` when none is typed any more. */
  function lookUp(word) {
    clearTimeout(timer)
    const mine = ++asked
    if (word === null) found.value = inUse.value = []
    else if (before === null) inUse.value = filesInUse()
    before = word
    const { root, node } = place.value
    if (!word || !root) return
    timer = setTimeout(async () => {
      try {
        const { children } = await filesAt(node).findFiles(root, word)
        if (mine === asked) found.value = children.map((child) => entry(child.path))
      } catch {
        // The files in use stay in the list.
      }
    }, SETTLE_MS)
  }

  function matching(word) {
    const wanted = word.replace(/\\/g, "/")
    const files = new Map()
    const known = word ? [...inUse.value, ...found.value] : inUse.value
    for (const file of known)
      if (!files.has(file.key) && file.shown.toLowerCase().includes(wanted))
        files.set(file.key, file)
    return [...files.values()].slice(0, word ? SHOWN : IN_USE)
  }

  /** The label of a file at `path` on `machine`, by default the one of the conversation. */
  const label = (path, machine = place.value.node) =>
    fileAttachment({ machine: "", ...namedFor(place.value, { path, machine }) })

  onScopeDispose(() => {
    clearTimeout(timer)
    asked += 1
  })
  return { lookUp, matching, label }
}
