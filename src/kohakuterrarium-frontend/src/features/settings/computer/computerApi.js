/** Client for ``/api/settings/computer``: where creatures work at a screen, on one node. */

import api from "@/platform/api/api"

const send = async (method, path, node, data) => {
  const params = node && node !== "_host" ? { node } : {}
  return (await api.request({ method, url: `/settings/computer${path}`, params, data })).data
}
const placePath = (place) => `/places/${encodeURIComponent(place)}`

export const computerAPI = {
  /** `{places, network, project_folder, known: [{id, chosen, status, reason, detail, size_mb, …}]}` */
  read: (node) => send("get", "", node),
  save: (node, values) => send("put", "", node, values),
  /** Terms to accept before the place can be set up: `[{id, text, fingerprint}]` */
  licences: (node, place) => send("get", `${placePath(place)}/licences`, node),
  setUp: (node, place, accepted = []) =>
    send("post", `${placePath(place)}/set-up`, node, { accepted }),
  /** A control only this place has, by its name in the place's `controls`. */
  control: (node, place, name, value) =>
    send("post", `${placePath(place)}/control`, node, { name, value }),
  clear: (node, place) => send("delete", placePath(place), node),
  desks: (node) => send("get", "/desks", node),
  deleteDesk: (node, desk) =>
    send("delete", `/desks/${encodeURIComponent(desk.place)}/${encodeURIComponent(desk.id)}`, node),
}
