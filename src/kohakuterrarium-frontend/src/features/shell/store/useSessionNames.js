import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { sessionLabel } from "@/features/shell/store/sessionLabels"
import { firstSessionName } from "@/features/shell/store/sessionName"

/**
 * What each session is called, everywhere it is shown: its own title, else its one-line summary,
 * else what was said first in it (as in History), else the name its server gives it. `rowOf` finds its row by the id it runs
 * under or its saved name, and `nameOf` its name: one of `given` (names the caller knows) when
 * no list has one, "" when nobody has. `creatureIn` is the same for a creature in it.
 */
export function useSessionNames() {
  const conversations = useConversationsStore()
  const instances = useInstancesStore()

  /** The session of a machine that is away is saved under the id it runs by. */
  const awayRow = (id) =>
    conversations.rows.find((row) => id && !row.runtime_id && row.saved_name === id)

  const rowOf = (id, savedName = "") =>
    conversations.rows.find(
      (row) => (id && row.runtime_id === id) || (savedName && row.saved_name === savedName),
    ) || awayRow(id)

  function nameOf(id, { savedName = "", given = [] } = {}) {
    const row = rowOf(id, savedName)
    const running = instances.list.find((one) => id && (one.id === id || one.graph_id === id))
    const listed = [running?.config_name, running?.session_name]
    const own = [sessionLabel(row), row === awayRow(id) ? row?.config_name : ""]
    return firstSessionName([...own, ...listed, ...given, row?.config_name], id)
  }

  /** The name to show for the creature `who` of a session: in one of Studio that of the creature it is about. */
  const creatureIn = (id, who) => rowOf(id)?.called?.[who] || who

  return { rowOf, awayRow, nameOf, creatureIn }
}
