/**
 * What the build of the page gives whoever imports `elkjs/lib/elk.bundled.js`: the graph and the
 * diagrams of Mermaid lay out in one worker, so that the file of the algorithm is there once.
 */

import ElkApi from "elkjs/lib/elk-api.js"
import workerUrl from "elkjs/lib/elk-worker.min.js?url"

let worker = null

const isPlain = (value) => [Object.prototype, null].includes(Object.getPrototypeOf(value))

/** `value` without what no worker can be sent: functions, elements and the like. */
export function sendable(value) {
  if (typeof value === "function" || typeof value === "symbol") return undefined
  if (!value || typeof value !== "object") return value
  if (Array.isArray(value)) return value.map(sendable)
  if (!isPlain(value)) return undefined
  return Object.fromEntries(Object.entries(value).map(([key, one]) => [key, sendable(one)]))
}

/** Put what the worker made of a graph into the `graph` itself, whose own objects stay the same. */
export function takeOver(graph, made) {
  for (const [key, value] of Object.entries(made)) {
    const own = graph[key]
    if (value === undefined) continue
    if (own && value && typeof own === "object" && typeof value === "object") takeOver(own, value)
    else graph[key] = value
  }
  return graph
}

export default class Elk {
  async layout(graph, options) {
    worker ??= new ElkApi({ workerUrl })
    return takeOver(graph, await worker.layout(sendable(graph), options))
  }
}
