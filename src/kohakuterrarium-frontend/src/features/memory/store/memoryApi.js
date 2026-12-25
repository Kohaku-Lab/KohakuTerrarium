/**
 * The memory of one creature: named notes it, its sub-agents and the user write.
 * The creature may run on another machine.
 */

import api from "@/platform/api/api"

const url = (session, creature) =>
  `/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/memory`

export const memoryAPI = {
  /**
   * `{notes, gone, kept, team}`: the newest first, each with `where` it is ("session",
   * "team" or "kept") and whether it said something else `earlier`; the deleted ones;
   * `{kind, name, path}` of whom kept notes are shared with and the folder they lie in,
   * or null; and whether others would see a team note. `kept.unread` has files that are
   * no readable note, `kept.former` projects whose folder is gone.
   */
  async read(session, creature) {
    return (await api.get(url(session, creature))).data
  },
  /**
   * Save a note, or delete it when `text` is null. `base` is the `change_id` that
   * was edited, "" for a new note; when the note changed since, nothing is saved
   * and `conflict` holds what it says now. A session note saved as
   * "team" or "kept" moves there. `stale` has the notes that still say what the new
   * text replaced, each with these `words`.
   */
  async write(session, creature, { name, text, base, where }) {
    return (await api.put(url(session, creature), { name, text, base, where })).data
  },
  /** What a note, also a deleted one, said before: the newest text first. */
  async earlier(session, creature, name, where) {
    const params = { name, where }
    return (await api.get(`${url(session, creature)}/earlier`, { params })).data.texts
  },
  /** Go on with the notes of the project that lay in `folder`; answers as `read`. */
  async takeOver(session, creature, folder) {
    return (await api.post(`${url(session, creature)}/take-over`, { folder })).data
  },
}
