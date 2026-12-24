import { reactive } from "vue"

const KEPT = 50
const typed = reactive(new Map())

/** What the user typed into the question `id`, also when its card was drawn anew; "" for nothing. */
export const typedAnswer = (id) => typed.get(id) ?? ""

/** Keep `text` for the question `id`, for the newest questions only. */
export function keepTypedAnswer(id, text) {
  typed.delete(id)
  if (text.trim()) typed.set(id, text)
  if (typed.size > KEPT) typed.delete(typed.keys().next().value)
}
