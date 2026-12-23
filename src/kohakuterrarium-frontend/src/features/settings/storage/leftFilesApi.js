/** Files on disk that no saved session shows any more: `{items, files, bytes}`. */

import api from "@/platform/api/api"

export const leftFilesAPI = {
  async list() {
    return (await api.get("/sessions/left-files")).data
  },
  /** Delete the files of these rows; the answer is the new list, and `kept` ids. */
  async remove(ids) {
    return (await api.post("/sessions/left-files/delete", { ids })).data
  },
}
