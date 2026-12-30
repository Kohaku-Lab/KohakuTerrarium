/** Client for `/api/lab/ssh`: the servers that are machines by the user's SSH alone. */

import api from "@/platform/api/api"

const PATH = "/lab/ssh"
const of = (id, verb) => `${PATH}/${encodeURIComponent(id)}/${verb}`

export const sshAPI = {
  read: async () => (await api.get(PATH)).data.servers,
  /** `{ text, folder, account }`; answers with the `id` of the server and all `servers`. */
  add: async (values) => (await api.post(PATH, values)).data,
  again: async (id) => (await api.post(of(id, "again"))).data.servers,
  knowHost: async (id, key) => (await api.post(of(id, "key"), { key })).data.servers,
  /** With `there` it first sends what is missing here; refused with `not_brought` when that
   * does not work, unless `anyway`. Takes as long as the work there needs to end. */
  remove: async (id, there, anyway = false) =>
    (await api.post(of(id, "remove"), { there, anyway }, { timeout: 300000 })).data,
}
