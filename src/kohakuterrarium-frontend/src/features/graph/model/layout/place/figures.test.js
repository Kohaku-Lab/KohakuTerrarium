// @vitest-environment node
import { expect, it } from "vitest"

import { buildGraphModel } from "@/features/graph/model/data/model"
import { DEFAULT_LAYERS, projectGraph } from "@/features/graph/model/data/projection"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { controlDock } from "@/features/graph/model/layout/place/dock"
import { groupBackdrops } from "@/features/graph/model/layout/place/elk"
import { creaturesOf, withFigures } from "@/features/graph/model/layout/place/figures"
import { directionOf, throughPorts, withHeadroom } from "@/features/graph/model/layout/route/ports"
import { STANDING, edgeAbove, freePlace } from "@/features/looks/graph/standing"

const CHANNEL = ["news"]
/** A team of `size` that talks in one channel, the second hands its work on to the third. */
function team(size) {
  const creatures = Array.from({ length: size }, (_, i) => ({
    creature_id: `c${i}`,
    name: `c${i}`,
    running: true,
    is_privileged: i === 0,
    listen_channels: CHANNEL,
    send_channels: i < 2 ? CHANNEL : [],
  }))
  const output_edges = [{ edge_id: "e", from: "c1", to_creature_id: "c2", with_content: true }]
  const graphs = [{ graph_id: "g", creatures, channels: [{ name: "news" }], output_edges }]
  const shown = projectGraph(buildGraphModel({ graphs }), {
    sessionId: "g",
    layers: DEFAULT_LAYERS,
  })
  return { ...shown, dock: controlDock(shown), ports: true }
}

/** The creatures over whose card a figure has no place. */
function without(projection, { boxes, chosen }) {
  const frames = groupBackdrops(withHeadroom(projection.groups, directionOf(chosen)), boxes)
  const heads = frames.map((frame) => ({ ...frame, height: 38 }))
  return creaturesOf(projection).filter((id) => {
    const card = boxes.get(id)
    const others = [...boxes].filter(([other]) => other !== id).map(([, box]) => box)
    const lift = edgeAbove(card, frames)
    return !freePlace({ ...card, y: card.y - lift }, STANDING, [...others, ...heads])
  })
}

const orderOf = (boxes) =>
  [...boxes].sort(([, a], [, b]) => a.y - b.y || a.x - b.x).map(([id]) => id)

it.each([0.7, 1, 1.6])(
  "each of a team of four has room for its figure, in the order they had, at a shape of %s",
  async (aspect) => {
    const projection = team(4)
    const canvas = { width: 1000 * aspect, height: 1000 }
    const laid = await layoutGraph(projection, "network", { aspect })
    const roomy = withFigures(laid, projection, creaturesOf(projection), canvas)
    expect(without(projection, laid)).not.toEqual([])
    expect(without(projection, roomy)).toEqual([])
    expect(orderOf(roomy.boxes)).toEqual(orderOf(laid.boxes))
    const { boxes, routes } = throughPorts(projection, roomy, { aspect })
    // The lines still end at the cards.
    for (const e of projection.edges.filter(({ id }) => routes.has(id))) {
      const ends = [routes.get(e.id)[0], routes.get(e.id).at(-1)]
      const meets = ({ x, y }, b) =>
        x >= b.x - 1 && x <= b.x + b.width + 1 && y >= b.y - 1 && y <= b.y + b.height + 1
      for (const id of [e.source, e.target])
        expect(ends.some((end) => meets(end, boxes.get(id)))).toBe(true)
    }
  },
)

it("leaves a drawing as it is that would get too small with that room", async () => {
  const projection = team(20)
  const laid = await layoutGraph(projection, "network", { aspect: 1.6 })
  const canvas = { width: 960, height: 600 }
  const { boxes, above } = withFigures(laid, projection, creaturesOf(projection), canvas)
  expect([...boxes]).toEqual([...laid.boxes])
  expect(above).toBeUndefined()
})
