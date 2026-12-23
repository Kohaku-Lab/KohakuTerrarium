/** The Gems of this account over HTTP. */

import api from "@/utils/api"

const one = (id, rest = "") => `/gems/${encodeURIComponent(id)}${rest}`
const data = async (request) => (await request).data

export const gemsAPI = {
  list: () => data(api.get("/gems")),
  options: () => data(api.get("/gems/options")),
  get: (id) => data(api.get(one(id))),
  create: (values) => data(api.post("/gems", values)),
  change: (id, values) => data(api.patch(one(id), values)),
  remove: (id) => data(api.delete(one(id))),
  /** `{session_id, creature_id}` of the session to talk to it in. */
  open: (id) => data(api.post(one(id, "/open"))),
  wake: (id) => data(api.post(one(id, "/wake"))),
  /** Until tomorrow morning; `{end: true}` ends the rest. */
  rest: (id, values = {}) => data(api.post(one(id, "/rest"), values)),
  /** `{entries, more}`, newest first; `before` is the `seq` of the last one known. */
  diary: (id, params = {}) => data(api.get(one(id, "/diary"), { params })),
  work: (id) => data(api.get(one(id, "/work"))),
  addWork: (id, values) => data(api.post(one(id, "/work"), values)),
  changeWork: (id, item, values) =>
    data(api.patch(one(id, `/work/${encodeURIComponent(item)}`), values)),
  removeWork: (id, item) => data(api.delete(one(id, `/work/${encodeURIComponent(item)}`))),
  results: (id) => data(api.get(one(id, "/results"))),
  opened: (id, result) => data(api.post(one(id, `/results/${encodeURIComponent(result)}/opened`))),
}
