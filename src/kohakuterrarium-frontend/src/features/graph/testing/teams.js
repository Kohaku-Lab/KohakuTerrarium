/** Teams for tests of the graph, in the shape of `GET /api/runtime/graph`. */

const member = (name, listen = [], send = [], more = {}) => ({
  creature_id: name,
  name,
  running: true,
  home_node: "_host",
  listen_channels: listen,
  send_channels: send,
  ...more,
})
const wire = (from, to, more = {}) => ({
  edge_id: `${from}-${to}`,
  from,
  to_creature_id: to,
  with_content: true,
  ...more,
})
const LEAD = { is_privileged: true }

function graph(creatures, wires = []) {
  const channels = new Set(creatures.flatMap((c) => [...c.listen_channels, ...c.send_channels]))
  return {
    graphs: [
      {
        graph_id: "g",
        creatures,
        channels: [...channels].map((name) => ({ name })),
        output_edges: wires,
      },
    ],
  }
}

const two = graph(
  [member("mika", ["talk"], [], LEAD), member("otto", [], ["talk"])],
  [wire("mika", "otto")],
)

const five = graph(
  [
    member("lead", ["results"], ["tasks"], LEAD),
    member("coder", ["tasks"], ["patches"]),
    member("painter", ["tasks"], ["patches"]),
    member("tester", ["patches"], ["results"]),
    member("writer", ["results"]),
  ],
  [wire("tester", "coder"), wire("lead", "writer")],
)

const away = { home_node: "attic" }
const twelve = graph(
  [
    member("lead", ["results"], ["tasks", "team"], LEAD),
    member("architect", ["tasks", "team"], ["design", "team"]),
    member("coder-a", ["design", "review"], ["patches"]),
    member("coder-b", ["design", "review"], ["patches"]),
    member("coder-c", ["design", "review"], ["patches"], away),
    member("reviewer-a", ["patches"], ["review", "results"], away),
    member("reviewer-b", ["patches"], ["review", "results"], away),
    member("tester", ["patches"], ["bugs"], away),
    member("writer", ["results"], ["docs"], away),
    member("translator", ["docs"], ["docs"], away),
    member("researcher", ["tasks"], ["design"]),
    member("triage", ["bugs"], ["tasks"]),
  ],
  [
    wire("architect", "lead", { with_content: false }),
    wire("tester", "triage"),
    wire("reviewer-a", "writer"),
    wire("coder-a", "coder-b"),
  ],
)

const squad = (s) => [
  member(`${s}-head`, ["plan"], [`todo-${s}`, "report"]),
  ...[0, 1, 2, 3, 4].map((k) =>
    member(`${s}-coder-${k}`, [`todo-${s}`, `review-${s}`], [`patch-${s}`]),
  ),
  ...[0, 1, 2].map((k) => member(`${s}-reviewer-${k}`, [`patch-${s}`], [`review-${s}`])),
]
const thirty = graph([
  member("lead", ["report"], ["plan"], LEAD),
  ...["web", "core", "docs"].flatMap(squad),
  member("helper-a", ["ask"], ["report"]),
  member("helper-b", ["plan"], ["ask"]),
])

export const TEAMS = { two, five, twelve, thirty }
