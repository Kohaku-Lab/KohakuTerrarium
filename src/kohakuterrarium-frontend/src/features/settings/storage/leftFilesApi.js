/** Files on disk the user may delete: of deleted sessions, old ones of upgraded sessions, copies of projects, and of KT itself. */

import api from "@/platform/api/api"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"

/** `list` gives `{items, bytes}`; `remove` deletes what these rows stand for and gives the new list and `kept`. */
const filesAt = (address) => ({
  async list() {
    return (await api.get(address, { timeout: SLOW_READ_TIMEOUT_MS })).data
  },
  // Every session is read through before its old file goes, which takes as long as it takes.
  async remove(ids) {
    return (await api.post(`${address}/delete`, { ids }, { timeout: 0 })).data
  },
})

/** What no saved session shows any more; `kept` are ids. */
export const leftFilesAPI = filesAt("/sessions/left-files")

/** What an older KT needs of sessions that go on in a newer file; `kept` are `{id, name, reason}`. */
export const oldFilesAPI = filesAt("/sessions/old-files")

/** The copies of projects that buds work in, `count` and `bytes` of all of them; `kept` are ids. */
export const budCopiesAPI = filesAt("/sessions/bud-copies")

/** What KT itself no longer uses; `kept` are ids. */
export const oldCopiesAPI = filesAt("/app/old-copies")
