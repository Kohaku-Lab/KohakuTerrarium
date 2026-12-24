/** Client for `/api/lab/joining`: whether other machines may join this KT. */

import api from "@/platform/api/api"

const PATH = "/lab/joining"

export const joiningAPI = {
  read: async () => (await api.get(PATH)).data,
  /** `{ on, place, port, address }`, each only where it is to change; answers like `read`. */
  change: async (values) => (await api.put(PATH, values)).data,
  token: async () => (await api.get(`${PATH}/token`)).data.token,
}
