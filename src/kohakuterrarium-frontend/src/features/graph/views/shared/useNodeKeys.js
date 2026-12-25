import { computed, inject, nextTick, onBeforeUnmount, onMounted, watch } from "vue"

import { groupTitle } from "@/features/graph/graphTheme"
import { nearestTo } from "@/features/graph/model/views/nearest"
import { useStatusText } from "@/features/graph/useStatusText"
import { byKeys } from "@/platform/keyboard/focus/stops"
import { enterPage } from "@/platform/keyboard/focus/regions"

/** The arrow keys, as steps on the canvas. */
const WAYS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }
const NODE = ".vue-flow__node"
const EDGE = ".vue-flow__edge"
const PORT = ".kt-graph-port"

/**
 * The canvas for the keyboard and for a screen reader: what each node and line is called, the
 * arrows from a node to the nearest one that way, Enter into the conversation in it or to the
 * card of a line. `el` is a ref to the canvas, `nodes` and `edges` are getters, `lineWords(id)`
 * says what a line does; `open(id)` opens a node or a card, `reveal(boxOf)` brings a place into view.
 * While a port is picked, Enter on a node connects the two.
 */
export function useNodeKeys({ el, view, nodes, edges, lineWords, open, reveal, t }) {
  const statusText = useStatusText()
  const pull = inject("ktPortPull", null)

  function nameOf({ data = {} }) {
    const { kind, item } = data.target || {}
    if (kind === "creature") {
      const rank = item.privileged && t("graph.node.privileged")
      return [item.name, rank, statusText(item)].filter(Boolean).join(", ")
    }
    if (kind === "channel") return t("said.channel", { name: item.name })
    if (kind === "group") return groupTitle(item, t)
    return data.label || undefined
  }
  /** Its name, and what connects it to others. */
  function heardAs(node) {
    const name = nameOf(node)
    if (!name) return undefined
    const lines = linesAt.value.get(node.id) || (node.type !== "group" && [t("said.noLines")])
    return [name, ...(lines || [])].join(". ")
  }
  const namedNodes = computed(() =>
    nodes().map((node) => ({
      ...node,
      ariaLabel: heardAs(node),
      focusable: Boolean(node.data?.target),
    })),
  )

  // By their ids alone: a drag moves the lines and renames none.
  const lineIds = computed(() =>
    edges()
      .map((edge) => edge.id)
      .join("\n"),
  )
  const wordsOf = computed(
    () => new Map(lineIds.value.split("\n").map((id) => [id, lineWords(id)])),
  )
  const namedLines = computed(() =>
    edges().map((edge) => ({ ...edge, ariaLabel: wordsOf.value.get(edge.id)?.join(", ") || null })),
  )

  /** What the lines at a node say, by the id of the node. */
  const linesAt = computed(() => {
    const said = new Map()
    for (const { id, source, target } of edges()) {
      const [line] = wordsOf.value.get(id) || []
      if (!line) continue
      for (const end of new Set([source, target])) said.set(end, [...(said.get(end) || []), line])
    }
    return said
  })

  const elementOf = (id) => el.value?.querySelector(`${NODE}[data-id="${CSS.escape(id)}"]`)

  /** The nodes an arrow can go to, with their sizes; a frame around others is none. */
  const stops = () =>
    nodes()
      .filter((node) => node.data?.target && node.type !== "group")
      .map(({ id, position, style }) => ({
        id,
        ...position,
        width: parseFloat(style.width),
        height: parseFloat(style.height),
      }))

  function mark(id) {
    const target = nodes().find((node) => node.id === id)?.data?.target
    if (target) view.select(target.kind, target.selectId || id)
  }

  function markLine(id) {
    const target = edges().find((edge) => edge.id === id)?.data?.target
    if (target) view.select("edge", id, target.item)
  }

  async function goTo(box) {
    mark(box.id)
    elementOf(box.id)?.focus({ preventScroll: true })
    await reveal(() => box)
    // One that was out of view is drawn only now.
    if (view.selection?.id === box.id) elementOf(box.id)?.focus({ preventScroll: true })
  }

  /** The port of the node `id` that the picked one can be connected to, if any. */
  const fitting = (id) => (pull?.state.armed && pull.state.targets.get(id)) || null

  /** Tab came to a node or a line: it is the one that is chosen. */
  function onFocusin({ target }) {
    if (!byKeys()) return
    if (target.matches(NODE)) {
      const { id } = target.dataset
      mark(id)
      pull?.aim(id, fitting(id))
    } else if (target.matches(EDGE)) markLine(target.dataset.id)
  }

  /** The element whose conversation or card Enter opens; the canvas itself stands for what is chosen. */
  function openFrom(target) {
    const id = target.matches(`${NODE}, ${EDGE}`) ? target.dataset.id : view.selection?.id
    if (!id) return
    if (!view.opened[id]) open(id)
    void nextTick(
      () =>
        view.opened[id] &&
        elementOf(id) &&
        enterPage(elementOf(id).querySelector(".kt-graph-opened")),
    )
  }

  /** Whether the key was one of these; a control inside a node has its own use for them. */
  function onKey(event) {
    const { target, key } = event
    const onPort = target.matches(PORT)
    if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return false
    if (target !== el.value && !onPort && !target.matches(`${NODE}, ${EDGE}`)) return false
    if (key === "Enter" && !onPort) {
      const { id } = target.dataset
      if (id && fitting(id)) pull.pick(id, fitting(id))
      else openFrom(target)
    } else if (WAYS[key]) {
      const all = stops()
      const from = all.find((box) => box.id === target.closest(NODE)?.dataset.id)
      const chosen = all.find((box) => box.id === view.selection?.id)
      const to = from ? nearestTo(from, all, WAYS[key]) : chosen || all[0]
      if (to) void goTo(to)
    } else return false
    event.preventDefault()
    return true
  }

  // A node or line that goes away leaves the focus to the canvas.
  watch(
    () => [...nodes(), ...edges()].map((one) => one.id),
    (ids) => {
      const own = document.activeElement?.closest(`${NODE}, ${EDGE}`)
      if (el.value?.contains(own) && !ids.includes(own.dataset.id))
        el.value.focus({ preventScroll: true })
    },
  )

  /** What Vue Flow leaves without a name or says in English. */
  function nameParts() {
    const names = {
      ".vue-flow__controls-zoomin": "shortcuts.zoomIn",
      ".vue-flow__controls-zoomout": "shortcuts.zoomOut",
      ".vue-flow__controls-fitview": "graph.toolbar.fit",
      '[id^="vue-flow__edge-desc"]': "keys.line",
    }
    for (const [part, key] of Object.entries(names))
      el.value?.querySelector(part)?.setAttribute("aria-label", t(key))
  }
  const words = computed(() => t("keys.line"))
  onMounted(() => watch(words, nameParts, { immediate: true, flush: "post" }))

  // Vue Flow calls each node "node" in English after its name.
  const plain = () => {
    for (const one of el.value.querySelectorAll(`${NODE}[aria-roledescription]`))
      one.removeAttribute("aria-roledescription")
  }
  const drawn = new MutationObserver(plain)
  onMounted(() => {
    plain()
    drawn.observe(el.value.querySelector(".vue-flow__nodes"), { childList: true })
  })
  onBeforeUnmount(() => drawn.disconnect())

  return { namedNodes, namedLines, onKey, onFocusin }
}
