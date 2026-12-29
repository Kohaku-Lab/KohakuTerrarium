/** The book about the user that all Gems of an account share, over HTTP. */

import api from "@/platform/api/api"

const line = (id, rest = "") => `/gems/book/lines/${encodeURIComponent(id)}${rest}`
const data = async (request) => (await request).data

export const bookAPI = {
  /** `{pages: [{id, title, lines: [{id, text, at, by, from}]}]}`, `by` being the Gems that wrote a
      line, null for the user, and `from` the conversation it comes from. */
  read: () => data(api.get("/gems/book")),
  /** `{page | title, text, due}`; `due` is `YYYY-MM-DD`, or `MM-DD` for every year. */
  add: (values) => data(api.post("/gems/book/lines", values)),
  /** `{text, was, due}`, an empty `due` for no day; 409 with the present line when it does not say `was` any more. */
  change: (id, values) => data(api.patch(line(id), values)),
  remove: (id) => data(api.delete(line(id))),
  restore: (id) => data(api.post(line(id, "/restore"))),
}
