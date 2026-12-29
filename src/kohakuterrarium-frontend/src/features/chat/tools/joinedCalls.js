import { computed, inject, onUnmounted, provide, reactive, toRaw, watch } from "vue"

import { growingOf, isBlank, isPlainCall, isThought } from "./chatToolGrouping.js"

const KEY = Symbol("joined-calls")

const saysNothing = (part) => !part?.type || isBlank(part)
const endsNoRun = (part) => isThought(part) || saysNothing(part)
const sameTurn = (a, b) => a.turnIndex == null || b.turnIndex == null || a.turnIndex === b.turnIndex

/** How many of `parts` are one run of calls and thoughts, up to the last call or what is no text after it. */
function leadingCalls(parts, growing) {
  let count = 0
  for (const [at, part] of parts.entries()) {
    if (isPlainCall(part)) count = at + 1
    else if (part === growing || !endsNoRun(part)) {
      if (count && part.type !== "text") count = at
      break
    }
  }
  return count
}

/** Whether `row` begins with words of an answer, thoughts before them aside. */
function beginsWithWords(row, growing) {
  const parts = (row?.role === "assistant" && row.parts) || []
  return parts.find((part) => part && (part === growing || !endsNoRun(part)))?.type === "text"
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
  // `[row, by]`: only thoughts are left of `row`, whose calls `by` draws.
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
    const writing = at === messages.length - 1 && row?._streaming === true
    const growing = first && growingOf(row.parts, writing)
    const joins = first && before && sameTurn(before, row) && (left || endsInCall(before))
    const count = joins ? leadingCalls(row.parts, growing) : 0
    if (left && (count || !beginsWithWords(row, growing))) before = takeThoughts(left)
    if (!count) return
    entry(before).more.push([row, count])
    entry(row).skip = count
    const rest = row.parts.slice(count)
    if (rest.length && writing) return
    if (rest.every(saysNothing)) {
      entry(before).covers = row
      first = before
    } else if (rest.every(endsNoRun)) thinking = [row, before]
  })
  if (thinking) takeThoughts(thinking)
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
 * `isWriting()`: whether what it draws ends where a row ends that is still being written.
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

  function isWriting() {
    const [row, count] = entry.value?.more.at(-1) || [message(), Infinity]
    return row._streaming === true && count >= (row.parts?.length || 0)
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
  return { partsOf, isWriting, rows, opened }
}
