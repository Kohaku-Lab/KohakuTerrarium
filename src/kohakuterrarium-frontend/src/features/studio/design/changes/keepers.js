/** What of the keeper's changes is still there after the user went on by hand. */

import { lineDiff } from "@/design/diff/lineDiff"
import {
  ELSEWHERE,
  KEYS,
  LISTS,
  partOfFile,
  wakersOf,
} from "@/features/studio/design/changes/units"
import { skillOf } from "@/features/studio/design/kinds"
import { same } from "@/features/studio/raise/anatomy/draft"

const told = (value) => JSON.stringify(value ?? null)
const linesOf = (text) => (text || "").split("\n")

/** Whether one of `now` came with `its`, or one that went with it is still gone. */
const holds = (before, its, now) =>
  its.some((one) => !before.includes(one) && now.includes(one)) ||
  before.some((one) => !its.includes(one) && !now.includes(one))

/** Whether `file`, which is neither config nor prompt, still has something of the keeper's. */
function fileHolds(before, its, file) {
  const [left, made] = [before.files?.[file], its.files[file]]
  if (!left) return false
  const unreadable = made.before == null && made.now == null
  return unreadable || holds(...[left.before, made.now, left.now].map(linesOf))
}

/**
 * Whether the piece `id` still has something that the keeper's state `its` changed in
 * `before`; each is `{ config, prompts }`. `files` of `its` has what the keeper changed in
 * the others as `{ path: { before, now } }`, and that of `before` what they are now.
 */
export function isStillThere(id, before, its, now) {
  const all = [before, its, now]
  const [old, made, is] = all.map((one) => one.config || {})
  const [kind, ...rest] = id.split(":")
  const name = rest.join(":")
  const files = Object.keys(its.prompts || {}).concat(Object.keys(before.prompts || {}))
  const mine = files.filter((file) =>
    kind === "skills" ? skillOf(file) === name : id === "who" && !skillOf(file),
  )
  if (mine.some((file) => holds(...all.map((one) => linesOf(one.prompts?.[file]))))) return true
  const code = Object.keys(its.files || {}).filter(
    (file) => partOfFile(file, [old, made, is]) === id,
  )
  if (code.some((file) => fileHolds(before, its, file))) return true
  if (KEYS[id])
    return KEYS[id].some((key) => !same(old[key], made[key]) && same(is[key], made[key]))
  if (id === "wakes")
    return holds(
      ...[old, made, is].map((one) => [...(one.triggers || []), ...wakersOf(one)].map(told)),
    )
  if (kind === "skills") return mine.length + code.length === 0
  if (LISTS[kind]) {
    const [was, came, stays] = [old, made, is].map((one) =>
      told((one[LISTS[kind]] || []).find((entry) => (entry?.name || entry) === name)),
    )
    return was === came ? code.length === 0 : stays === came
  }
  const others = Object.keys({ ...old, ...made }).filter((key) => !ELSEWHERE.includes(key))
  return others.some((key) => !same(old[key], made[key]) && same(is[key], made[key]))
}

/** The text `now` without what `its` changed in `before`; what the user wrote since stays. */
export function withoutIts(before, its, now) {
  if (before === undefined || now === undefined || same(its, now)) return before
  const back = stepsFrom(its || "", before)
  const since = stepsFrom(its || "", now)
  const kept = []
  linesOf(its)
    .concat(null)
    .forEach((line, at) => {
      // What stands in the place of a line of the keeper's goes with it.
      const instead = at > 0 && back.gone.has(at - 1) && since.gone.has(at - 1)
      // What comes back stands where it stood: next to the line before it.
      kept.push(...back.added(at))
      if (!instead) kept.push(...since.added(at))
      if (line !== null && !back.gone.has(at) && !since.gone.has(at)) kept.push(line)
    })
  return kept.join("\n")
}

/** From one text to another: `gone` has the lines that go, `added(at)` those that come before line `at`. */
function stepsFrom(text, other) {
  const gone = new Set()
  const come = new Map()
  let at = 0
  for (const one of lineDiff(text, other)) {
    if (one.kind === "add") come.set(at, [...(come.get(at) || []), one.text])
    else {
      if (one.kind === "del") gone.add(at)
      at++
    }
  }
  return { gone, added: (line) => come.get(line) || [] }
}
