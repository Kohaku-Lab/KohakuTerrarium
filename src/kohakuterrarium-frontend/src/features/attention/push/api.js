/** Client for ``/api/push``: notifications while no page of KT is open. */

import api from "@/platform/api/api"

const send = async (method, path = "", body) =>
  (await api.request({ method, url: `/push${path}`, data: body })).data

const device = (id) => `/devices/${encodeURIComponent(id)}`

export const pushAPI = {
  /** `{key, devices: [{id, name, since, trouble}], off: [id]}` */
  read: () => send("get"),
  put: (subscription) => send("put", "/devices", subscription),
  remove: (id) => send("delete", device(id)),
  /** `{sent, trouble}` */
  tryIt: (id) => send("post", `${device(id)}/try`),
}
