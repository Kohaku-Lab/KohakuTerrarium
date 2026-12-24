/**
 * Pulling a line from port to port. A tap (or Enter) picks a port and the next
 * one the port it goes to. Every node has at most one port that fits, so the
 * end snaps to it as soon as the pointer is near it or over its node.
 *
 * `state`: `from` (the end that stays), `armed` (picked by a tap), `point`
 * (the free end, canvas coordinates), `to` (the end it snaps to), `bare` (the
 * free end is on the empty canvas), `targets` (node id → port it could go to),
 * `waits` (why the node under the free end, or the one that stays, cannot be
 * changed now), `finger` (a finger pulls). `act.waits(node)` tells that, "" when it can;
 * `act.line(event)` takes the line at a place and tells whether one is there.
 */

import { onBeforeUnmount, shallowReactive } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import { joinOf, matchingPort } from "@/features/graph/model/join"
import { PORTS, portPoint } from "@/features/graph/model/ports"

const START_PX = 5
const SNAP_PX = 44
const RIM_PX = 14
// The dot of a port, as a finger hits it. The rest of its area is for lines too, which end there.
const DOT_PX = 14
const DOT = 8

const idle = () => ({
  from: null,
  armed: false,
  point: null,
  to: null,
  bare: false,
  targets: new Map(),
  waits: "",
  finger: false,
})

export function usePortPull({ nodeOf, boxes, direction, edges, flowPoint, zoom, act }) {
  const state = shallowReactive(idle())
  let press = null

  function begin(nodeId, port, armed) {
    const from = { node: nodeOf(nodeId), port }
    const targets = new Map()
    const waits = act.waits(from.node)
    for (const id of waits ? [] : boxes.value.keys()) {
      const node = id !== nodeId && nodeOf(id)
      const fits = node && !act.waits(node) && matchingPort(from, node, edges.value)
      if (fits) targets.set(id, fits)
    }
    Object.assign(state, idle(), { from, armed, targets, waits })
  }

  function cancel() {
    release()
    Object.assign(state, idle())
  }

  /** End what the pressing pointer began; a port picked before stays picked. */
  function drop() {
    if (press?.pulling) cancel()
    else release()
  }

  // A port lies half outside its node, so its reach counts as the node's.
  const covers = (box, { x, y }) => {
    const rim = RIM_PX / zoom()
    const [across, along] = direction.value === "down" ? [0, rim] : [rim, 0]
    return (
      x >= box.x - across &&
      x <= box.x + box.width + across &&
      y >= box.y - along &&
      y <= box.y + box.height + along
    )
  }

  /** Why a line cannot go to the node at `point`, though it has a port that fits. */
  function waitsAt(point) {
    const [id] = [...boxes.value].find(([id, box]) => nodeOf(id) && covers(box, point)) || []
    const node = id && id !== state.from.node.id && nodeOf(id)
    return node && matchingPort(state.from, node, edges.value) ? act.waits(node) : ""
  }

  function snapTo(point) {
    let best = null
    let bestDistance = SNAP_PX / zoom()
    for (const [id, port] of state.targets) {
      const box = boxes.value.get(id)
      if (!box) continue
      const node = nodeOf(id)
      const middle = portPoint(box, { kind: node.kind, port }, direction.value)
      const distance = covers(box, point) ? 0 : Math.hypot(middle.x - point.x, middle.y - point.y)
      if (distance > bestDistance) continue
      best = { node, port }
      bestDistance = distance
    }
    return best
  }

  function finish(target) {
    const { from } = state
    cancel()
    if (target) act.join(joinOf(from, target))
  }

  function onMove(e) {
    if (!press.pulling) {
      if (Math.hypot(e.clientX - press.x, e.clientY - press.y) < START_PX) return
      press.pulling = true
      begin(press.nodeId, press.port, false)
      state.finger = e.pointerType === "touch"
    }
    state.point = flowPoint(e)
    state.to = snapTo(state.point)
    state.waits = act.waits(state.from.node) || waitsAt(state.point)
    state.bare =
      !state.to &&
      !state.waits &&
      ![...boxes.value.values()].some((box) => covers(box, state.point))
  }

  function onUp(e) {
    if (e.type === "pointercancel") return cancel()
    const { pulling, nodeId, port, beside } = press
    press = null
    if (!pulling) {
      if (beside && !state.armed && act.line(e)) return
      // The ports of a node lie close together for a finger: it means the one that fits.
      const fits = e.pointerType === "touch" && state.armed && state.targets.get(nodeId)
      return pick(nodeId, fits || port)
    }
    const { from, bare, to } = state
    finish(to)
    if (bare) act.empty(from)
  }

  function onKey(e) {
    if (e.key !== "Escape" || !state.from) return
    e.stopPropagation()
    cancel()
  }

  function release() {
    press?.letGo()
    press = null
  }

  /** The port closest to the pointer: the areas of ports overlap for a finger, those of two nodes too. */
  function portUnder(e, hit) {
    const { x, y } = flowPoint(e)
    let best = { ...hit, away: Infinity }
    for (const [nodeId, box] of boxes.value) {
      const { kind } = nodeOf(nodeId) || {}
      for (const port of kind ? Object.keys(PORTS[kind]) : []) {
        const p = portPoint(box, { kind, port }, direction.value)
        const away = Math.hypot(p.x - x, p.y - y)
        if (away < best.away) best = { nodeId, port, away }
      }
    }
    return best
  }

  function onPress(e, onNode, onPort) {
    if (e.button !== 0 || !act.allowed()) return
    e.stopPropagation()
    const { nodeId, port, away } = portUnder(e, { nodeId: onNode, port: onPort })
    const beside = e.pointerType === "touch" && away > Math.max(DOT, DOT_PX / zoom())
    release()
    const letGo = holdPointer(e, { move: onMove, end: onUp })
    press = { x: e.clientX, y: e.clientY, nodeId, port, beside, pulling: false, letGo }
  }

  /** The pointer or the focus reaches a port (`null`: leaves it) while another is picked. */
  function aim(nodeId, port) {
    if (!state.armed) return
    state.to = port && state.targets.get(nodeId) === port ? { node: nodeOf(nodeId), port } : null
  }

  /** A tap on a port, or Enter on it. */
  function pick(nodeId, port) {
    if (state.armed) {
      const same = state.from.node.id === nodeId && state.from.port === port
      if (state.targets.get(nodeId) === port) return finish({ node: nodeOf(nodeId), port })
      if (same) return cancel()
    }
    begin(nodeId, port, true)
  }

  window.addEventListener("keydown", onKey, true)
  onBeforeUnmount(() => {
    release()
    window.removeEventListener("keydown", onKey, true)
  })

  return { state, onPress, pick, aim, cancel, drop }
}
