import { computed, inject, onUnmounted, provide, reactive, toRaw, watch } from "vue"

import { isBlank, isPlainCall, isThought } from "./chatToolGrouping.js"

const KEY = Symbol("joined-calls")

const saysNothing = (part) => !part?.type || isBlank(part)
const endsNoRun = (part) => isThought(part) || saysNothing(part)
const sameTurn = (a, b) => a.turnIndex == null || b.turnIndex == null || a.turnIndex === b.turnIndex

/** How many of `parts` are calls, and thoughts before them, before anything else is said; a last text may still grow. */
function leadingCalls(parts) {
  let count = 0
  for (const [at, part] of parts.entries()) {
    if (isPlainCall(part)) count = at + 1
    else if (part?.type && !isThought(part) && (at === parts.length - 1 || !isBlank(part))) break
  }
  return count
}

const callsOf = ([row, count]) =>
  row.parts.slice(0, count).filter((part) => isPlainCall(part) || isThought(part))

/**
 * Which rows of `messages` draw the calls of others: calls that follow each other belong together,
 * also when answered approvals without a row of their own (`isDecision`) lie between them.
 *
 * Gives by the raw row `{ skip, more, covers }`: how many of its first parts stand further up,
 * `[row, count]` for the first parts of later rows that it draws, and the last row of which it
 * draws everything, null without one.
 */
export function joinedCalls(messages, isDecision) {
  const found = new Map()
  const entry = (row) => {
    const raw = toRaw(row)
    if (!found.has(raw)) found.set(raw, { skip: 0, more: [], covers: null })
    return found.get(raw)
  }
  const endsInCall = (row) => {
    const own = row.parts.slice(found.get(toRaw(row))?.skip || 0)
    return isPlainCall(own.findLast((part) => !endsNoRun(part)))
  }
  let first = null
  let asked = false
  // `[row, by]`: only thoughts are left of `row`, whose calls `by` draws; the next call takes them along.
  let thinking = null
  const takeThoughts = ([row, by]) => {
    entry(by).more.splice(-1, 1, [row, row.parts.length])
    entry(row).skip = row.parts.length
    entry(by).covers = row
    return by
  }
  messages.forEach((row, at) => {
    if (isDecision(row)) return void (asked = true)
    let before = asked ? first : null
    const left = thinking
    asked = false
    thinking = null
    first = row?.role === "assistant" && row.parts?.length ? row : null
    if (!first || !before || !sameTurn(before, row)) return
    const count = leadingCalls(row.parts)
    if (!count || !(left || endsInCall(before))) return
    if (left) before = takeThoughts(left)
    entry(before).more.push([row, count])
    entry(row).skip = count
    const rest = row.parts.slice(count)
    if (rest.length && at === messages.length - 1) return
    if (!rest.every(saysNothing)) {
      if (rest.every(endsNoRun)) thinking = [row, before]
      return
    }
    entry(before).covers = row
    first = before
  })
  return found
}

const sameEntry = (one, other) =>
  one?.skip === other.skip &&
  one.covers === other.covers &&
  one.more.length === other.more.length &&
  one.more.every(([row, count], at) => row === other.more[at][0] && count === other.more[at][1])

/** Joins the calls of the rows below; `coveredBy(message)` is the last row that this one draws whole. */
export function provideJoinedCalls(messages, isDecision) {
  const joined = computed((before) => {
    const now = joinedCalls(messages(), isDecision)
    let changed = before?.size !== now.size
    for (const [row, entry] of now) {
      const known = before?.get(row)
      if (sameEntry(known, entry)) now.set(row, known)
      else changed = true
    }
    return changed ? now : before
  })
  provide(KEY, { joined, opened: new WeakMap() })
  return { coveredBy: (message) => joined.value.get(toRaw(message))?.covers || null }
}

/**
 * The calls that the row of `message()` draws. `partsOf(parts)` gives its own parts with those of
 * later rows and without those drawn further up, `rows` the rows they are from. `opened` tells
 * which calls the user opened; a call that comes from another row stays as it was there.
 */
export function useJoinedCalls(message) {
  const { joined, opened: known } = inject(KEY, null) || {}
  const entry = computed(() => joined?.value.get(toRaw(message())))
  const rows = computed(() => [message(), ...(entry.value?.more || []).map(([row]) => row)])
  const opened = known?.get(toRaw(message())) ?? reactive({})

  function partsOf(parts) {
    if (!entry.value) return parts
    const { skip, more } = entry.value
    return [...parts.slice(skip), ...more.flatMap(callsOf)]
  }

  function take([row, count]) {
    const other = known.get(toRaw(row))
    if (!other || other === opened) return
    for (const { id } of callsOf([row, count]).filter((call) => call.id != null))
      for (const key of [id, `batch_${id}`]) {
        if (other[key]) opened[key] = true
        delete other[key]
      }
  }

  if (known) {
    watch(
      [() => toRaw(message()), entry],
      ([row]) => {
        known.set(row, opened)
        entry.value?.more.forEach(take)
      },
      { immediate: true },
    )
    onUnmounted(() => {
      const row = toRaw(message())
      if (known.get(row) === opened) known.delete(row)
    })
  }
  return { partsOf, rows, opened }
}
