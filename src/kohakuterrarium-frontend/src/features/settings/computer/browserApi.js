/** Client for ``/api/settings/browser``: the browser of the creatures of one node. */

import api from "@/platform/api/api"

const send = async (method, path, node, data) => {
  const params = node && node !== "_host" ? { node } : {}
  return (await api.request({ method, url: `/settings/browser${path}`, params, data })).data
}

/** Each answers `{open, program: {status, uses, chromium, fetched, …}, logins: {used, signing_in, …}}`. */
export const browserAPI = {
  read: (node) => send("get", "", node),
  save: (node, open) => send("put", "", node, { open }),
  setUp: (node, chromium) => send("post", "/set-up", node, { chromium }),
  use: (node, program) => send("put", "/program", node, { program }),
  remove: (node) => send("delete", "/program", node),
  signIn: (node) => send("post", "/sign-in", node),
  signedIn: (node) => send("delete", "/sign-in", node),
  empty: (node) => send("delete", "/logins", node),
}
