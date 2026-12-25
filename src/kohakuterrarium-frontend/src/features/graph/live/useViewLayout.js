/**
 * Shared layout plumbing for the node-link views: runs a placement whenever
 * the layout structure changes, publishes the chosen candidate and its
 * metrics, applies hand-dragged positions on top, and signals when the
 * viewport should fit the new layout.
 */

import { computed, nextTick, onScopeDispose, ref, shallowRef, watch } from "vue"

import { isFew, joined } from "@/features/graph/model/layout/place/join"
import { useI18n } from "@/platform/i18n/i18n"

// View store → Map(kind of view → {key, ...} of the arrangement it showed last).
const shownLast = new WeakMap()

/**
 * @param view       per-surface view store
 * @param input      computed {nodes: [{id, kind, ...}], edges, groups}
 * @param structure  computed string; a change triggers a new layout
 * @param run        async (input, {aspect}) => {boxes, routes, chosen?, metrics?, tried?};
 *                   with room for figures also `above`, the room over the drawing, and `rowGap`;
 *                   a change of `view.viewportAspect` re-runs it and refits
 * @param placement  computed string (optional): while it stays the same, a change of `structure`
 *                   leaves every node where it is; so does one in which a few nodes come or go
 * @param sizeOf     (node) => {width, height}
 * @param fitScope   computed string; a change makes the next layout fit the viewport
 */
export function useViewLayout({ view, input, structure, run, sizeOf, fitScope, placement = null }) {
  const { t } = useI18n()
  const positions = shallowRef(new Map())
  const routes = shallowRef(new Map())
  const chosen = ref("")
  const above = ref(0)
  const layoutError = ref("")
  const fitSignal = ref(0)
  // Counts the arrangements that came to an end, whatever that was.
  const layoutEnds = ref(0)
  let token = 0
  let lastFitScope = null
  // The placement the shown positions are for, and whether links changed on it since.
  let placedFor = null
  let kept = false
  // The nodes of the last arrangement, what it was fitted for, and whether one is under way.
  let arranged = new Set()
  let arrangedFor = null
  let rowGap
  let running = false
  // The picture this kind of view was left with, while the same arrangement is shown again.
  let leftWith = null

  if (!shownLast.has(view)) shownLast.set(view, new Map())
  const [memory, kind] = [shownLast.get(view), view.view]
  const keyNow = () => `${structure.value}|${fitScope.value}|${view.viewportAspect}`

  /** Keep what is shown for `key`, for when this kind of view is chosen again. */
  function remember(key) {
    // Another view that was just chosen reads the team its own way.
    if (view.view !== kind) return
    const [boxes, info] = [positions.value, view.layoutInfo]
    const shown = {
      boxes,
      routes: routes.value,
      chosen: chosen.value,
      above: above.value,
      rowGap,
      ...info,
      kept,
    }
    memory.set(kind, { key, shown })
  }

  const recalled = (key) => (memory.get(kind)?.key === key ? memory.get(kind).shown : null)

  async function relayout() {
    const mine = ++token
    running = true
    // A canvas that is being put up tells its shape now, and that begins a new layout.
    await Promise.resolve()
    await nextTick()
    if (mine !== token) return
    await arrange(mine)
    if (mine !== token) return
    running = false
    layoutEnds.value += 1
  }

  async function arrange(mine) {
    const target = placement?.value
    if (!input.value.nodes.length) {
      positions.value = new Map()
      routes.value = new Map()
      view.setLayoutInfo(null)
      return
    }
    try {
      const aspect = view.viewportAspect
      const key = keyNow()
      const again = recalled(key)
      const picture = (again && memory.get(kind).picture) || null
      const result = again || (await run(input.value, { aspect }))
      if (mine !== token) return
      leftWith = picture
      positions.value = result.boxes
      chosen.value = result.chosen || ""
      above.value = result.above || 0
      rowGap = result.rowGap
      placedFor = target
      arranged = new Set(result.boxes.keys())
      arrangedFor = fitScope.value
      kept = !!result.kept
      routes.value = result.routes || new Map()
      view.setLayoutInfo(
        result.metrics
          ? { chosen: result.chosen, metrics: result.metrics, tried: result.tried }
          : null,
      )
      layoutError.value = ""
      remember(key)
      const scope = `${fitScope.value}|${aspect}`
      if (scope !== lastFitScope) {
        lastFitScope = scope
        fitSignal.value += 1
      }
    } catch (err) {
      if (mine === token)
        layoutError.value = t("graph.layoutFailed", { error: err?.message || String(err) })
    }
  }

  /** Take a few nodes that came or went into the arrangement as it is; false when it has to be made anew. */
  function takeIn() {
    if (!placement || placedFor === null || running || arrangedFor !== fitScope.value) return false
    const { nodes } = input.value
    const came = nodes.filter((n) => !arranged.has(n.id)).length
    if (!isFew(came + arranged.size - (nodes.length - came), arranged.size)) return false
    const all = joined(input.value, boxes.value, rowGap)
    if (!all) return false
    positions.value = all
    placedFor = placement.value
    return true
  }

  function onChange([links], [before] = []) {
    if (links !== before && placement && placedFor !== placement.value && takeIn()) kept = true
    const stays = placement && placedFor !== null && placedFor === placement.value
    if (!stays) return relayout()
    if (links === before) return kept ? undefined : relayout()
    kept = true
    remember(keyNow())
  }

  watch([structure, () => view.viewportAspect], onChange, { immediate: true })
  // A view switched away from drops its in-flight layout; only the shown view reports.
  onScopeDispose(() => {
    token += 1
  })

  const picture = {
    keep(shown) {
      const last = memory.get(kind)
      if (last) last.picture = shown
    },
    back() {
      const shown = leftWith
      leftWith = null
      return shown
    },
  }

  const boxes = computed(() => {
    const out = new Map()
    for (const n of input.value.nodes) {
      const size = sizeOf(n)
      const override = view.positionOverrides[n.id]
      const laid = positions.value.get(n.id)
      const pos = override
        ? { x: override.x, y: override.y }
        : laid
          ? { x: laid.x, y: laid.y }
          : null
      if (pos) out.set(n.id, { ...pos, width: size.width, height: size.height })
    }
    return out
  })

  return { boxes, routes, chosen, above, layoutError, fitSignal, layoutEnds, picture, relayout }
}
