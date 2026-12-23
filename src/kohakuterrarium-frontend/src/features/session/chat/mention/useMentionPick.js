/** The word being typed after an `@` in the composer, and picking a member or a file for it. */

import { computed, nextTick, ref, watch } from "vue"

import { begunMention, withPicked } from "@/features/session/chat/mention/begunWord"

/**
 * `box()` is the text field and `write(text)` puts a new draft. `members(word)`
 * lists members, the best first; `files` is what `useNamedFiles` returns, and
 * `attach(file)` adds the label of a picked one.
 */
export function useMentionPick({
  box,
  write,
  members = () => [],
  files = null,
  attach = () => {},
}) {
  const begun = ref(null)
  const selected = ref(0)
  const word = computed(() => begun.value?.word ?? null)
  const options = computed(() => {
    if (word.value === null) return []
    const found = members(word.value).map((member) => ({
      kind: "member",
      key: `member:${member.name}`,
      member,
    }))
    const named = files?.matching(word.value) || []
    return [...found, ...named.map((file) => ({ kind: "file", key: `file:${file.key}`, file }))]
  })
  // Without a match the list stays away, so an address with an @ in it can be written in peace.
  const open = computed(() => !!begun.value && (options.value.length > 0 || !begun.value.word))
  // Files arrive while the list is open; the marked line stays one of the list.
  watch(
    () => options.value.length,
    (count) => selected.value >= count && (selected.value = 0),
  )
  watch(word, (now) => files?.lookUp(now))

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

  function choose(option) {
    const el = box()
    if (!el || !begun.value) return
    const { start } = begun.value
    close()
    // A command takes text only, so it gets the path itself.
    const command = el.value.startsWith("/")
    let picked = option.kind === "member" ? `@${option.member.name}` : `@${option.file.name}`
    if (option.kind === "file" && command) picked = option.file.shown
    void put(withPicked(el.value, start, el.selectionEnd, picked))
    if (option.kind === "file" && !command) attach(option.file)
  }

  /** Write `@name ` where the caret is. */
  function insert(name) {
    const el = box()
    if (el) void put(withPicked(el.value, el.selectionStart, el.selectionEnd, `@${name}`))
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
    const count = options.value.length
    if (event.key === "Escape") {
      dismissed = begun.value.start
      close()
    } else if (count && event.key === "ArrowDown") selected.value = (selected.value + 1) % count
    else if (count && event.key === "ArrowUp") selected.value = (selected.value + count - 1) % count
    else if (count && (event.key === "Enter" || event.key === "Tab") && !event.shiftKey)
      choose(options.value[selected.value])
    else return false
    event.preventDefault()
    event.stopPropagation()
    return true
  }

  return { options, word, selected, open, look, close, choose, insert, begin, onKey }
}
