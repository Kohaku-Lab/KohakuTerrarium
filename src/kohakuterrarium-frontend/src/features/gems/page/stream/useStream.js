/**
 * The form of the conversation on the page of a Gems (`transcriptForm.js`): the rows of a wake
 * are folded under what its diary says of it, those of other creatures under one line, but for
 * what it says to the user then. Days and what is new are marked. While a wake runs its words
 * stand as they come.
 */

import { computed, h, ref, shallowRef, toRaw, watch } from "vue"

import { inboundOf } from "@/features/chat/store/inbound/inboundGroups"
import { perMessage } from "@/features/chat/transcript/places"
import AsideRow from "@/features/gems/diary/AsideRow.vue"
import DiaryRow from "@/features/gems/diary/DiaryRow.vue"
import QuietRow from "@/features/gems/diary/QuietRow.vue"
import StreamMark from "@/features/gems/diary/StreamMark.vue"
import { firstWords, hasWords, lastWords } from "@/features/gems/model/steps"
import { dayHeading, isForUser, streamOf } from "@/features/gems/model/stream"

const HIDDEN = { hidden: true, heads: [], sign: "hidden" }
const HEADS = {
  day: StreamMark,
  fresh: StreamMark,
  wake: DiaryRow,
  quiet: QuietRow,
  aside: AsideRow,
}

// Told only when a message gets its first words, not at each of them.
const saysOf = perMessage(hasWords)

/** What the stream asks of a message; its text and its calls are none of it. */
const factsOf = (message) => ({
  key: message.id,
  role: message.role,
  at: message.timestamp ? Date.parse(message.timestamp) / 1000 : 0,
  why: message.why || null,
  wake: message.wake ?? null,
  midTurn: !!message.injectedMidTurn,
  inbound: !!inboundOf(message),
  // A question or an approval, which is answered where it stands.
  asks: !!message.uiEventType,
  // What it made for the user.
  made: ["pearl", "widget"].includes(message.role),
  get says() {
    return saysOf(message)
  },
  message: toRaw(message),
})

/**
 * `entries` are those of the diary, oldest first, and `loaded` whether they have come, `fresh`
 * the ids of results not seen before,
 * `End` stands below the newest row, `on` has `open(session)` and `file(path)`. `folds(message)`
 * tells whether the calls of a message are one line of words.
 */
export function useStream({ entries, loaded, fresh, End, on, t, locale }) {
  const view = shallowRef(null)
  const opened = ref(new Set())
  function toggle(key) {
    const now = new Set(opened.value)
    now.delete(key) || now.add(key)
    opened.value = now
  }

  const facts = perMessage(factsOf)
  const rows = computed(() => (view.value?.messages.value || []).map(facts))
  const items = computed(() =>
    streamOf(rows.value, entries.value, { whole: !view.value || view.value.whole() }),
  )
  const isFresh = (item) => !!item.entry?.did?.some((one) => fresh.value.has(one.result))
  const firstFresh = computed(() => items.value.find(isFresh) || null)

  /** Say something to it as the user, like a button in its words does. */
  const say = (text) => view.value?.say(text)

  /** `[heads, hides, whole]` of an item: what stands above its rows, whether a row of it is left out, and whether their calls stand as in every chat. */
  function formOf(item, isLast) {
    if (item.kind === "talk") return [[], (row) => row.inbound]
    if (item.kind === "quiet")
      return [
        [{ is: "quiet", key: `quiet:${item.quiet[0].seq}`, of: item.quiet, props: { row: item } }],
        () => true,
      ]
    const key = `${item.kind}:${item.at}`
    const open = opened.value.has(key)
    const head = { is: item.kind, key, of: [item.entry, open], on: { onToggle: () => toggle(key) } }
    if (item.kind === "aside") {
      head.of.push(item.turns.length)
      return [
        [{ ...head, props: { at: item.at, count: item.turns.length, open } }],
        (row) => !open && !isForUser(row),
      ]
    }
    const own = item.turn?.rows || []
    const runs = isLast && !item.entry
    const asks = own.some((row) => row.asks)
    const why = item.entry?.why || own[0]?.why || []
    const more = { onOpen: on.open, onFile: on.file, onSay: say }
    const steps = (open || runs) && own.length > 1
    // Its hello stays; what it says between its steps at other wakes is folded with them.
    const says = item.entry && !steps && why.some((one) => one.kind === "first")
    const messages = own.map((row) => row.message)
    const hello = says ? firstWords(messages) : ""
    const last = lastWords(messages, item.entry?.said || "")
    const words = {
      hello,
      last,
      ...view.value?.uiOf(messages.findLast((one) => one.role === "assistant")),
    }
    head.of.push(runs, asks, own.length > 1, hello)
    return [
      [
        {
          ...head,
          on: { ...head.on, ...more },
          props: { entry: item.entry, at: item.at, why, open: open || runs, steps, asks, ...words },
        },
      ],
      (row) => row === own[0] || !(steps || row.asks || row.made),
      open && !!item.entry,
    ]
  }

  /** `{forms, tail, whole}`: the form of each message, the heads below the last one, and the messages that show their calls. */
  const drawn = computed(() => {
    const forms = new Map()
    const wholes = new Set()
    let heads = []
    let before = null
    items.value.forEach((item, index) => {
      const day = dayHeading(item, before, t, locale())
      before = item
      if (day) heads.push({ is: "day", key: `day:${item.at}`, of: [day], props: { day } })
      if (item === firstFresh.value)
        heads.push({ is: "fresh", key: "fresh", of: [], props: { fresh: true } })
      const [own, hides, whole] = formOf(item, index === items.value.length - 1)
      heads.push(...own)
      for (const turn of item.turns || [item.turn].filter(Boolean))
        for (const row of turn.rows) {
          const hidden = hides(row)
          if (whole) wholes.add(row.message)
          // A line over rows of several days stands where the newest of them begins.
          const carries = heads.length && row === (item.turns || [item.turn])[0].rows[0]
          if (!carries) {
            forms.set(row.message, hidden ? HIDDEN : null)
            continue
          }
          forms.set(row.message, { hidden, heads, sign: `${hidden}` })
          heads = []
        }
    })
    return { forms, tail: heads, wholes }
  })

  const same = (one, other) =>
    one.hidden === other.hidden &&
    one.heads.length === other.heads.length &&
    one.heads.every(({ key, of }, i) => {
      const its = other.heads[i]
      return (
        key === its.key && of.length === its.of.length && of.every((part, n) => part === its.of[n])
      )
    })
  // A row is drawn again only when its own form changes.
  const known = new WeakMap()
  const formFor = perMessage((message) => {
    const now = drawn.value.forms.get(toRaw(message)) || null
    const before = known.get(message)
    if (now && before && same(now, before)) return before
    known.set(message, now)
    return now
  })
  const headOf = ({ is, key, props, on: listeners }) =>
    h(HEADS[is], { key, ...props, ...listeners })

  function make(column) {
    view.value = column
    return {
      draw(parts, message) {
        const form = formFor(message)
        if (!form) return parts.length > 1 ? parts : parts[0]
        const shown = form.hidden ? [] : parts
        if (!form.heads.length && !shown.length) return h("span", { hidden: true })
        return h("div", { class: "flex flex-col gap-3 min-w-0" }, [
          ...form.heads.map(headOf),
          ...shown,
        ])
      },
      End: () => [...drawn.value.tail.map(headOf), h(End)],
    }
  }

  function showFrom(item) {
    const [row] = item?.turn?.rows || []
    if (row) void view.value.show(row.key)
  }
  /** The wake that is over at the end, past those that found nothing; undefined for anything else. */
  const lastWake = computed(() => {
    const last = items.value.findLast((item) => item.kind !== "quiet")
    return last?.kind === "wake" && last.entry ? last : undefined
  })
  // It opens at the beginning of what is new, or of its last wake while nobody spoke since.
  const stopOpening = watch(
    () => !!rows.value.length && loaded.value,
    (ready) => {
      if (!ready) return
      stopOpening()
      if (!firstFresh.value) showFrom(lastWake.value)
    },
    { flush: "post" },
  )
  const stopFresh = watch(
    [firstFresh, () => rows.value.length],
    ([item, count]) => {
      if (!item || !count) return
      stopFresh()
      showFrom(item)
    },
    { flush: "post" },
  )
  // Whoever watched a wake stands at its beginning when it is over.
  let running = null
  watch(
    items,
    (now) => {
      const last = now.at(-1)
      const [row] = (last?.kind === "wake" && last.turn?.rows) || []
      if (row && last.entry && running === row.key && view.value.follows()) showFrom(last)
      running = row && !last.entry ? row.key : null
    },
    { flush: "post" },
  )

  /** When the oldest message that is loaded was written, in seconds since 1970; 0 without one. */
  const since = computed(() => rows.value.find((row) => row.at)?.at || 0)
  const beside = computed(() => !!view.value?.beside())
  const folds = (message) => !drawn.value.wholes.has(toRaw(message))
  return { make, since, beside, folds, say, focus: () => view.value?.focus() }
}
