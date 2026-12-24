/** Whether a creature works now, asked of the server: what a page shows may be some seconds old. */

import { runtimeGraphAPI } from "@/platform/api/api"
import { creatureStatus } from "@/features/graph/model/data/model"

/**
 * Whether a creature of the running `session`, or one on the machine `node`, works now:
 * a turn, a question to the user, a sub-agent or a command. Also when the server does not say.
 */
export async function someoneWorks({ session, node }) {
  try {
    const { graphs = [] } = await runtimeGraphAPI.snapshot()
    return graphs
      .filter((graph) => !session || graph.graph_id === session)
      .flatMap((graph) =>
        (graph.creatures || []).filter(
          (one) => !node || (one.home_node || graph.node_id || "_host") === node,
        ),
      )
      .some((one) => creatureStatus(one) === "busy")
  } catch {
    return true
  }
}
