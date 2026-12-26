/** Where spoken words go among written ones. Pure. */

const WIDE = /[\u2e80-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]/
/** What follows a word without a space, and what a word follows without one. */
const CLOSES = /^[\s.,;:!?)\]}%。，、；：！？）」』”’]/
const OPENS = /[\s([{（「『“‘/]$/

/** The gap between `left` and `right`: Chinese needs none, a Latin word on either side does. */
function gap(left, right) {
  if (!left || !right || OPENS.test(left) || CLOSES.test(right)) return ""
  return WIDE.test([...left].at(-1)) && WIDE.test([...right][0]) ? "" : " "
}

/** `{ text, end }`: `draft` with `said` in the place of what lies between `from` and `to`, and where it ends. */
export function withSpoken(draft, said, [from, to]) {
  const before = draft.slice(0, from)
  const after = draft.slice(to)
  const head = before + gap(before, said) + said
  return { text: head + gap(said, after) + after, end: head.length }
}
