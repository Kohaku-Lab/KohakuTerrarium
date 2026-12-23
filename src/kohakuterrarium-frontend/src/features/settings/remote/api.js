/** Client for ``/api/remote-access``: use from other devices. */

import api from "@/platform/api/api"

const send = async (method, path, body) =>
  (await api.request({ method, url: `/remote-access${path}`, data: body })).data

export const remoteAccessAPI = {
  /** Whether this page is at the computer, a paired device, or neither. */
  self: () => send("get", "/self"),
  leave: () => send("post", "/self/leave"),
  status: () => send("get", ""),
  open: (way) => send("post", "/open", { way }),
  /** Get the program a way needs; call it only after the user agreed. */
  download: (way) => send("post", `/ways/${encodeURIComponent(way)}/download`),
  logIn: (way) => send("post", `/ways/${encodeURIComponent(way)}/login`),
  setUp: (way, values) => send("post", `/ways/${encodeURIComponent(way)}/setup`, values),
  forgetSetup: (way) => send("delete", `/ways/${encodeURIComponent(way)}/setup`),
  close: () => send("post", "/close"),
  newCode: () => send("post", "/code"),
  /** Show a code for a page of another website; `page` is its address, or empty. */
  newPageCode: (page, here) => send("post", "/pages/code", { page, here }),
  answer: (id, allow) => send("post", `/requests/${encodeURIComponent(id)}`, { allow }),
  /** Whether requests from the internet get in while KT has no login. */
  setPublic: (allow) => send("post", "/public", { allow }),
  removeDevice: (id) => send("delete", `/devices/${encodeURIComponent(id)}`),
}
