/** Client for `/api/lab/joined`: this computer as a machine of other KohakuTerrariums. */

import api from "@/platform/api/api"

const PATH = "/lab/joined"
const one = (id) => `${PATH}/${encodeURIComponent(id)}`

/**
 * `leave` also answers `told`: false when the other KT did not hear it, so that its user has to
 * remove this computer. All answer `{ hosts, asking: { number, host } | null,
 * failed: { reason, detail } | null }`.
 */
export const joinedAPI = {
  read: async () => (await api.get(PATH)).data,
  join: async (address, code) => (await api.post(PATH, { address, code })).data,
  giveUp: async () => (await api.delete(`${PATH}/asking`)).data,
  move: async (id, address) => (await api.put(`${one(id)}/address`, { address })).data,
  again: async (id) => (await api.post(`${one(id)}/again`)).data,
  atLogin: async (id, on) => (await api.put(`${one(id)}/at-login`, { on })).data,
  leave: async (id) => (await api.delete(one(id))).data,
}
