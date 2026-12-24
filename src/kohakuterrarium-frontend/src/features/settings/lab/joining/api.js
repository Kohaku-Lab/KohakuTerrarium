/** Client for `/api/lab/joining`: whether other machines may join this KT. */

import api from "@/platform/api/api"

const PATH = "/lab/joining"

export const joiningAPI = {
  read: async () => (await api.get(PATH)).data,
  /** `{ on, place, port, address }`, each only where it is to change; answers like `read`. */
  change: async (values) => (await api.put(PATH, values)).data,
  /** The pass code for the machines of the caller, or of `account`. */
  token: async (account) => (await api.get(`${PATH}/token`, { params: { account } })).data.token,
}
