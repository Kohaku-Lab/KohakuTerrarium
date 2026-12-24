/** The looks this account has made, over HTTP. */

import api from "@/platform/api/api"

const data = async (request) => (await request).data
const BYTES = { headers: { "Content-Type": "application/octet-stream" }, timeout: 0 }
const part = (draft, name) => `/looks/drafts/${draft}/${name}`

export const looksAPI = {
  /** `{looks, limits}` */
  list: () => data(api.get("/looks")),
  /** A new draft from a zip file, or an empty one. Every answer about a draft is all of it. */
  begin: (zip) => data(api.post("/looks/drafts", zip, BYTES)),
  put: (draft, name, file) =>
    data(api.put(part(draft, name), file, { ...BYTES, params: { name: file.name } })),
  drop: (draft, name) => data(api.delete(part(draft, name))),
  /** Makes a look of a draft. */
  keep: (draft, name) => data(api.post("/looks", { draft, name })),
  /** Shows a running creature with a look, from now on. */
  give: (sessionId, creatureId, look) => {
    const [session, creature] = [sessionId, creatureId].map(encodeURIComponent)
    return data(api.post(`/sessions/active/${session}/creatures/${creature}/look`, { look }))
  },
  /** `{gems}`: the new look of each Gems that had this one, by the id of the Gems. */
  remove: (id) => data(api.delete(`/looks/${id}`)),
  picture: ({ id, version }, name) =>
    data(api.get(`/looks/${id}/${name}.webp`, { params: { v: version }, responseType: "blob" })),
}
