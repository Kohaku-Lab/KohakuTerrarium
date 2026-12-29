/** Client for ``/api/remote-access``: use from other devices. */

import api from "@/platform/api/api"

const send = async (method, path, body) =>
  (await api.request({ method, url: `/remote-access${path}`, data: body })).data

const agent = (id) => `/agents/${encodeURIComponent(id)}`

/** Agents elsewhere that use this computer; all but the last two answer with the status. */
export const remoteAgentsAPI = {
  open: (way) => send("post", "/agents/open", { way }),
  close: (way) => send("post", "/agents/close", { way }),
  /** The user adds an agent now, so its question may come forward by itself. */
  expect: () => send("post", "/agents/expect"),
  answer: (id, allow) => send("post", `/agents/requests/${encodeURIComponent(id)}`, { allow }),
  addFolder: (path) => send("post", "/agents/folders", { path }),
  removeFolder: (id) => send("delete", `/agents/folders/${encodeURIComponent(id)}`),
  /** `{ screen, manage }`: what it may use besides files and commands. */
  change: (id, values) => send("patch", agent(id), values),
  remove: (id) => send("delete", agent(id)),
  /** An address with a key, for one that cannot sign in: `{ id, address }`. */
  addKey: (name, way) => send("post", "/agents/keys", { name, way }),
  address: async (id) => (await send("get", `${agent(id)}/address`)).address,
}

/** Machines of other networks that run creatures of this KT; all answer with the status. */
export const remoteMachinesAPI = {
  open: (way) => send("post", "/machines/open", { way }),
  close: (way) => send("post", "/machines/close", { way }),
  /** Show a code; `account` is whose machine it will be, that of who allows it without one. */
  newCode: (account) => send("post", "/machines/code", { account }),
  remove: (id) => send("delete", `/machines/${encodeURIComponent(id)}`),
}

/** The caller's own phone, for an account without the rights to manage every device. */
export const ownPhoneAPI = {
  /** `{ address, here, code, code_voided, request, devices }`; `page` is where the caller is. */
  status: (page) => send("get", `/mine?page=${encodeURIComponent(page)}`),
  newCode: (page) => send("post", "/mine/code", { page }),
  answer: (id, allow) => send("post", `/mine/requests/${encodeURIComponent(id)}`, { allow }),
  removeDevice: (id) => send("delete", `/mine/devices/${encodeURIComponent(id)}`),
}

export const remoteAccessAPI = {
  /** Whether this page is at the computer, a paired device, or neither. */
  self: () => send("get", "/self"),
  leave: () => send("post", "/self/leave"),
  /** Lets this paired device use another open address too: `{ link, ticket }`. */
  elsewhere: (address) => send("post", "/self/elsewhere", { address }),
  status: () => send("get", ""),
  open: (way) => send("post", "/open", { way }),
  /** Get the program a way needs; call it only after the user agreed. */
  download: (way) => send("post", `/ways/${encodeURIComponent(way)}/download`),
  logIn: (way) => send("post", `/ways/${encodeURIComponent(way)}/login`),
  setUp: (way, values) => send("post", `/ways/${encodeURIComponent(way)}/setup`, values),
  forgetSetup: (way) => send("delete", `/ways/${encodeURIComponent(way)}/setup`),
  close: (way) => send("post", "/close", { way }),
  newCode: () => send("post", "/code"),
  /** Show a code for a page of another website; `page` is its address, or empty. */
  newPageCode: (page, here) => send("post", "/pages/code", { page, here }),
  answer: (id, allow) => send("post", `/requests/${encodeURIComponent(id)}`, { allow }),
  /**
   * Whether requests from the internet get in while KT has no login; for the desktop app
   * whether those that ask for `name` do.
   */
  setPublic: (allow, name) => send("post", "/public", { allow, name }),
  removeDevice: (id) => send("delete", `/devices/${encodeURIComponent(id)}`),
}
