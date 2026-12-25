/** Client for `/api/lab/joining`: whether other machines may join this KT. */

import api from "@/platform/api/api"

const PATH = "/lab/joining"

export const joiningAPI = {
  read: async () => (await api.get(PATH)).data,
  /** `{ on, place, port, address }`, each only where it is to change; answers like `read`. */
  change: async (values) => (await api.put(PATH, values)).data,
  /** The pass code for machines of `account`, by its id; without one for the caller's own. */
  token: async (account) => (await api.get(`${PATH}/token`, { params: { account } })).data.token,
}
