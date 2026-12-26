import { expect, it } from "vitest"

import { sendable, takeOver } from "@/platform/elk/inWorker"

it("lays a graph out in place, with what no worker can be sent left out and still there", () => {
  const drawn = document.createElement("p")
  const label = { width: 9, drawn }
  const child = { id: "a", width: 50, padding: undefined, label, onClick: () => {} }
  const edge = { id: "e", sources: ["a"], targets: ["a"], labels: [{ width: 4 }] }
  const graph = { id: "root", children: [child], edges: [edge] }

  const sent = structuredClone(sendable(graph))
  expect(sent.children[0].label).toEqual({ width: 9, drawn: undefined })
  Object.assign(sent.children[0], { x: 12, y: 34 })
  sent.edges[0].sections = [{ startPoint: { x: 1, y: 2 }, endPoint: { x: 3, y: 4 } }]
  sent.edges[0].labels[0].x = 7

  expect(takeOver(graph, sent)).toBe(graph)
  expect(graph.children[0]).toBe(child)
  expect([child.x, child.y, child.label.drawn]).toEqual([12, 34, drawn])
  expect([edge.sections[0].endPoint, edge.labels]).toEqual([{ x: 3, y: 4 }, [{ width: 4, x: 7 }]])
})
