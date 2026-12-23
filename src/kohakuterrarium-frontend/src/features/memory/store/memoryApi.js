/**
 * The memory of one creature: named notes it, its sub-agents and the user write.
 * The creature may run on another machine.
 */

import api from "@/platform/api/api"

const url = (session, creature) =>
  `/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/memory`

export const memoryAPI = {
  /**
   * `{notes, kept, team}`: the newest first, each with `where` it is ("session", "team"
   * or "kept"); `{kind, name, path}` of whom kept notes are shared with and the folder
   * they lie in, or null; and whether others would see a team note.
   */
  async read(session, creature) {
    return (await api.get(url(session, creature))).data
  },
  /**
   * Save a note, or delete it when `text` is null. `base` is the `change_id` that
   * was edited, "" for a new note; when the note changed since, nothing is saved
   * and `conflict` holds what it says now. A session note saved as
   * "team" or "kept" moves there.
   */
  async write(session, creature, { name, text, base, where }) {
    return (await api.put(url(session, creature), { name, text, base, where })).data
  },
}
