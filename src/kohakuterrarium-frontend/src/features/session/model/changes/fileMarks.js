/**
 * Which lines of files the creatures of a session changed and nobody has committed
 * or taken back since. One for a session: `refresh()` reads the conversations and
 * asks git, `changed(path, node)` marks a file in a list, `paths` are those on this server,
 * `marksIn(file)` gives the places in a text, and `follow(creature)` has the changes where a
 * creature works read each time as well, until what it returns is called.
 */

import { computed, shallowReactive, shallowRef, toRaw } from "vue"

import { findChange, placesOf } from "@/features/chat/tools/change/changeHunks"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { changesOf } from "@/features/chat/changes/changesOf"
import { THIS_SERVER } from "@/features/files/filesAt"
import { creaturePlace } from "@/features/files/reference/creaturePlace"
import { fileKey, fullPath, pathKey } from "@/features/files/paths"
import { useChanges } from "@/features/session/touch/files/useChanges"
import { terrariumAPI } from "@/platform/api/api"

const shared = new WeakMap()
const keyOf = (path) => pathKey(fullPath("", path))

export function useFileMarks(ctx) {
  if (!shared.has(ctx)) shared.set(ctx, create(ctx))
  return shared.get(ctx)
}

function create(ctx) {
  // By `fileKey`: `{path, creature, node, items}`, items oldest first.
  const files = shallowRef(new Map())
  // By `fileKey`: the lines git calls changed, as `[from, to]`; null when git knows nothing of the file.
  const uncommitted = shallowReactive(new Map())
  const git = useChanges(ctx)
  const followed = new Set()
  let asked = 0

  function follow(creature) {
    followed.add(creature)
    return () => followed.delete(creature)
  }

  function read() {
    const found = new Map()
    for (const [tab, messages] of Object.entries(toRaw(ctx.chat.messagesByTab) || {})) {
      if (tab.startsWith("ch:")) continue
      const creature = creatureNameFor(tab, ctx.chat._rootSourceName)
      const { node } = creaturePlace(ctx, creature)
      for (const item of changesOf(messages)) {
        const key = fileKey(node, item.change.path)
        const file = found.get(key) || { path: item.change.path, node, items: [] }
        file.items.push({ ...item, creature })
        found.set(key, file)
      }
    }
    files.value = found
  }

  /** Read the conversations, and then what of it is committed. */
  async function refresh() {
    const mine = (asked += 1)
    read()
    const changers = [...files.value.values()].flatMap((f) => f.items.map((i) => i.creature))
    for (const creature of new Set(changers)) void ctx.undo.follow(creature)
    const others = [...followed].map((creature) => creature()).filter(Boolean)
    await Promise.all(
      [...new Set([...changers, ...others])].map(async (creature) => {
        const answer = await git.load(creature)
        if (mine === asked) await compare(creature, answer, () => mine === asked)
      }),
    )
  }

  async function compare(creature, answer, current) {
    const root = answer?.root && `${keyOf(answer.root)}/`
    for (const [key, file] of files.value) {
      if (!file.items.some((item) => item.creature === creature)) continue
      const at = keyOf(file.path)
      if (!root || !at.startsWith(root)) {
        uncommitted.set(key, null)
        continue
      }
      const row = answer.files.find((one) => keyOf(fullPath(answer.root, one.path)) === at)
      const lines = row ? await linesOf(creature, answer.root, row) : []
      if (!current()) return
      uncommitted.set(key, lines)
    }
  }

  async function linesOf(creature, root, row) {
    try {
      const { hunks } = await terrariumAPI.getDiff(ctx.sessionId.value, creature, {
        path: row.path,
        oldPath: row.old_path,
        root,
        context: 0,
      })
      if (!hunks?.length) return null
      return hunks.map((h) => [h.new_start, h.new_start + Math.max(h.new_lines, 1) - 1])
    } catch {
      return null
    }
  }

  const open = ({ change, creature }, n) => !ctx.undo.isUndone(creature, change, n)

  function changed(path, node) {
    const key = fileKey(node, path)
    const file = files.value.get(key)
    if (!file || uncommitted.get(key)?.length === 0) return false
    return file.items.some((item) => placesOf(item.change).some((n) => open(item, n)))
  }

  /**
   * The places in `text`, top down: `{id, from, to, item, n}`. A place where lines are
   * only gone has `to` before `from`. `saved` is the text on disk, which git compared.
   */
  function marksIn({ path, node, text, saved }) {
    const key = fileKey(node, path)
    const file = files.value.get(key)
    if (!file) return []
    const lines = text.split("\n")
    const disk = saved == null || saved === text ? lines : saved.split("\n")
    const ranges = uncommitted.get(key)
    const isNew = (place) => {
      if (!ranges) return true
      const at = findChange(disk, place)
      return !!at && ranges.some(([from, to]) => from <= at.to + 1 && to >= at.from - 1)
    }
    return file.items
      .flatMap((item) => (item.change.hunks || []).map((place, n) => ({ item, place, n })))
      .filter(({ item, place, n }) => open(item, n) && isNew(place))
      .flatMap(({ item, place, n }) => {
        const at = findChange(lines, place)
        return at ? [{ id: `${item.change.id}:${n}`, ...at, item, n, before: place.old }] : []
      })
      .sort((a, b) => a.from - b.from)
  }

  const paths = computed(() =>
    [...files.value.values()]
      .filter(({ node, path }) => node === THIS_SERVER && changed(path))
      .map(({ path }) => fullPath("", path)),
  )

  return { refresh, read, follow, changed, paths, marksIn }
}
