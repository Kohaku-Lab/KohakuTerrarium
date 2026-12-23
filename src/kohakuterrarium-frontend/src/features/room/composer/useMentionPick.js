/** The name being typed after an `@` in the composer, and picking it from the members. */

import { computed, nextTick, ref } from "vue"

import { begunMention, mentionable, withMention } from "@/features/room/model/mentions"

/** `box()` is the text field; `write(text)` puts a new draft. */
export function useMentionPick({ room, box, write }) {
  const begun = ref(null)
  const selected = ref(0)
  const names = computed(() =>
    begun.value ? mentionable(room.members.value, room.rows.value, begun.value.word) : [],
  )
  // Without a match the list stays away, so an address with an @ in it can be written in peace.
  const open = computed(() => !!begun.value && (names.value.length > 0 || !begun.value.word))

  // Where the `@` stands whose list was sent away with Esc.
  let dismissed = -1

  /** Read the text field after its text or caret changed. */
  function look() {
    const el = box()
    const at = el && el.selectionStart === el.selectionEnd ? el.selectionStart : null
    let next = at === null ? null : begunMention(el.value, at)
    if (next?.start !== dismissed) dismissed = -1
    else next = null
    if (next?.start !== begun.value?.start || next?.word !== begun.value?.word) selected.value = 0
    begun.value = next
  }
  const close = () => (begun.value = null)

  async function put({ text, caret }) {
    write(text)
    await nextTick()
    const el = box()
    el?.focus({ preventScroll: true })
    el?.setSelectionRange(caret, caret)
    look()
  }

  function choose(name) {
    const el = box()
    if (!el || !begun.value) return
    const { start } = begun.value
    close()
    void put(withMention(el.value, start, el.selectionEnd, name))
  }

  /** Write `@name ` where the caret is. */
  function insert(name) {
    const el = box()
    if (el) void put(withMention(el.value, el.selectionStart, el.selectionEnd, name))
  }

  /** Write the `@` itself, which opens the list. */
  function begin() {
    const el = box()
    if (!el) return
    const before = el.value.slice(0, el.selectionStart)
    const sign = /[A-Za-z0-9._]$/.test(before) ? " @" : "@"
    const text = before + sign + el.value.slice(el.selectionEnd)
    void put({ text, caret: before.length + sign.length })
  }

  /** Handle a key while the list is open; true when it was the list's. */
  function onKey(event) {
    if (!open.value || event.isComposing) return false
    const count = names.value.length
    if (event.key === "Escape") {
      dismissed = begun.value.start
      close()
    } else if (count && event.key === "ArrowDown") selected.value = (selected.value + 1) % count
    else if (count && event.key === "ArrowUp") selected.value = (selected.value + count - 1) % count
    else if (count && (event.key === "Enter" || event.key === "Tab") && !event.shiftKey)
      choose(names.value[selected.value].name)
    else return false
    event.preventDefault()
    event.stopPropagation()
    return true
  }

  return { names, selected, open, look, close, choose, insert, begin, onKey }
}
