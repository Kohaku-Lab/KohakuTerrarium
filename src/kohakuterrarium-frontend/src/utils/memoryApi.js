/**
 * The memory of one creature: named notes it, its sub-agents and the user write.
 * The creature may run on another machine.
 */

import api from "@/utils/api"

const url = (session, creature) =>
  `/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/memory`

export const memoryAPI = {
  /**
   * `{notes, kept}`: the newest first, each with `where` it is ("session" or "kept"),
   * and `{kind, name}` of whom kept notes are shared with, or null.
   */
  async read(session, creature) {
    return (await api.get(url(session, creature))).data
  },
  /**
   * Save a note, or delete it when `text` is null. `base` is the `change_id` that
   * was edited, "" for a new note; when the note changed since, nothing is saved
   * and `conflict` holds what it says now. A session note saved as "kept" moves there.
   */
  async write(session, creature, { name, text, base, where }) {
    return (await api.put(url(session, creature), { name, text, base, where })).data
  },
}
