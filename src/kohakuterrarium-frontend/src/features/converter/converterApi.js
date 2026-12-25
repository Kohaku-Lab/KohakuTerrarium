/** Client for ``/api/settings/media``: what opens the sounds and videos given to the creatures of one node. */

import api from "@/platform/api/api"

const send = async (method, path, node) => {
  const params = node && node !== "_host" ? { node } : {}
  return (await api.request({ method, url: `/settings/media${path}`, params })).data
}

/** Each answers `{status, uses, program, has_fetched, newer, size_mb, stage, fault}`. */
export const converterAPI = {
  read: (node) => send("get", "", node),
  setUp: (node) => send("post", "/set-up", node),
  remove: (node) => send("delete", "/converter", node),
}
