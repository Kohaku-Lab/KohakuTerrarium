/**
 * A view of the graph without its page: the nodes of a team as they are laid
 * out, the lines between them as they are drawn, and nodes that are dragged
 * and opened as the page does it.
 */

import { computed, ref, shallowRef } from "vue"

import { useLines } from "@/features/graph/live/useLines"
import { buildGraphModel } from "@/features/graph/model/data/model"
import { DEFAULT_LAYERS, projectGraph } from "@/features/graph/model/data/projection"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { controlDock } from "@/features/graph/model/layout/place/dock"
import { closedPlace, withRoom } from "@/features/graph/model/layout/place/room"
import { directionOf, throughPorts, withHeadroom } from "@/features/graph/model/layout/route/ports"
import { buildFlowInput } from "@/features/graph/model/views/flow"

const OPEN = { width: 460, height: 560 }

async function laidOut(team, view, aspect) {
  const network = view === "network"
  const shown = projectGraph(buildGraphModel(team), {
    sessionId: "g",
    groupBy: "auto",
    channelMode: network ? "node" : "inline",
    layers: network
      ? DEFAULT_LAYERS
      : { ...DEFAULT_LAYERS, privilegedListen: true, privilegedSend: true, direct: false },
  })
  const input = network
    ? { ...shown, dock: controlDock(shown), ports: true }
    : buildFlowInput(shown, { privilegedLinks: "chips" })
  const laid = throughPorts(input, await layoutGraph(input, view, { aspect }), { aspect })
  return { input, laid }
}

/** Team → Map(view and shape → its arrangement), which every stage of it starts from. */
const arranged = new WeakMap()

function arrangementOf(team, view, aspect) {
  if (!arranged.has(team)) arranged.set(team, new Map())
  const [known, key] = [arranged.get(team), `${view} ${aspect}`]
  if (!known.has(key)) known.set(key, laidOut(team, view, aspect))
  return known.get(key)
}

/** @param {"network"|"flow"} view */
export async function stage(team, view, aspect = 1.6) {
  const { input, laid } = await arrangementOf(team, view, aspect)
  const closed = shallowRef(laid.boxes)
  const opened = ref({})
  const heldId = ref(null)
  const drag = shallowRef(null)
  const places = computed(() =>
    [...closed.value].map(([id, box]) => ({
      id,
      ...box,
      ...(drag.value?.id === id ? drag.value.at : null),
      open: opened.value[id] || null,
    })),
  )
  const boxes = computed(() => withRoom(places.value, heldId.value))
  const direction = directionOf(laid.chosen)
  const groups = input.ports ? withHeadroom(input.groups, direction) : input.groups
  const lines = useLines({
    view: { edgeStyle: "orthogonal" },
    drawing: computed(() => ({ ...input, groups })),
    closed: computed(() => new Map(places.value.map((p) => [p.id, p]))),
    boxes,
    heldId,
    routes: shallowRef(laid.routes),
    chosen: ref(laid.chosen),
  })

  return {
    boxes: () => boxes.value,
    groups,
    /** Map(id → {points, ends: [id, id]}) of every line between two ports, as drawn. */
    lines: () =>
      new Map(
        lines.lines.value
          .filter((e) => e.ends && !e.layoutOnly)
          .map((e) => [
            e.id,
            { points: lines.drawnBy(e).points, ends: e.ends.map((end) => end.id) },
          ]),
      ),
    open: (id) => (opened.value = { ...opened.value, [id]: OPEN }),
    dragTo(id, at) {
      heldId.value = id
      drag.value = { id, at }
    },
    drop() {
      const { id, at } = drag.value
      const place = closedPlace(places.value, id, at)
      closed.value = new Map(closed.value).set(id, { ...closed.value.get(id), ...place })
      drag.value = null
      heldId.value = null
    },
  }
}
