/**
 * Opening things where they are, for a view on a canvas: a creature or channel
 * grows below its head and the others make room; a line, a group, a question
 * and what the view does not draw as a node get a card at their place.
 */

import { computed } from "vue"

import { usePlaceCard } from "@/features/graph/canvas/opened/usePlaceCard"
import { GROUP_PAD } from "@/features/graph/model/layout/place/elk"
import { closedPlace, withRoom } from "@/features/graph/model/layout/place/room"

const FRAME = 2 * GROUP_PAD.side

/**
 * @param view     per-surface view store
 * @param host     ref to the view's FlowHost
 * @param closed   computed Map(id → box) with every node closed
 * @param kindOf   (id) => "creature" | "channel" for a node that can open
 * @param lines    () => edges a card can be about
 * @param drawn    () => {nodes, edges}: the elements on the canvas
 */
export function useInPlace({ view, host, closed, kindOf, lines, drawn }) {
  const places = computed(() =>
    [...closed.value].map(([id, box]) => ({
      id,
      ...box,
      open: (kindOf(id) && view.opened[id]) || null,
    })),
  )
  const heldId = computed(() => Object.keys(view.dragPositions)[0] || null)
  const boxes = computed(() => withRoom(places.value, heldId.value))

  const { card, subject, show, close: closeCard, ask } = usePlaceCard(view, lines)
  const cardAt = computed(() => host.value.placeOf(card.value.at))

  /** Canvas point a card without a click belongs to: the line's middle or the node's corner. */
  function anchorOf(id) {
    const { nodes, edges } = drawn()
    const data = edges.find((e) => e.id === id)?.data
    const ends = data?.ports || (data?.points && [data.points[0], data.points.at(-1)])
    if (ends) return { x: (ends[0].x + ends[1].x) / 2, y: (ends[0].y + ends[1].y) / 2 }
    const node = nodes.find((n) => n.id === id)
    return node ? { ...node.position } : host.value.toFlow(host.value.middle())
  }

  function showCard(at = null, { id = view.selection?.id, request = null } = {}) {
    show(at || anchorOf(id), { id, request })
  }

  /** Bring a node into view, with the frame of its group and the lines beside it where there is room. */
  const reveal = (id) => host.value.reveal(() => boxes.value.get(id), FRAME)

  /** The card at a point of the window; a question alone has no `id`. */
  function cardAtWindow(at, what) {
    showCard(at && host.value.toFlow(at), { id: null, ...what })
  }

  /** Something named in a card or an opened node was picked: bring its node into view, else show its card. */
  function goTo(id, at = card.value?.at) {
    if (closed.value.has(id)) void reveal(id)
    else if (id) showCard(at, { id })
  }

  /** Open a creature or channel where it is, on the tab `tab`; false when it has no node here. */
  function openNode(id = view.selection?.id, tab = "chat") {
    const kind = closed.value.has(id) && kindOf(id)
    if (!kind) return false
    view.openNode(id, kind, tab, host.value.readableRoom())
    void reveal(id)
    return true
  }

  function onOpen(id = view.selection?.id) {
    if (view.opened[id] && kindOf(id)) view.closeNode(id)
    else if (id && !openNode(id)) showCard(null, { id })
  }

  view.setPlacing((positions) => {
    const [[id, at]] = Object.entries(positions)
    return Object.keys(positions).length === 1
      ? { [id]: closedPlace(places.value, id, at) }
      : positions
  })

  return {
    boxes,
    heldId,
    card,
    subject,
    cardAt,
    closeCard,
    ask,
    showCard,
    goTo,
    onOpen,
    exposed: {
      fit: () => host.value?.fit(),
      rearrange: () => host.value?.rearrange(),
      openNode,
      showCard: cardAtWindow,
      goTo: (id, at) => goTo(id, at && host.value.toFlow(at)),
    },
  }
}
