/**
 * Per-surface graph view state (one store per graph tab or graph panel):
 * scope, view mode, grouping, layers, collapse, search, focus, selection,
 * sample data, and manual position overrides.
 */

import { defineStore } from "pinia"
import { computed, ref, shallowRef } from "vue"

import { useGraphLiveStore } from "@/features/graph/store/live"
import { buildGraphModel, indexModel } from "@/features/graph/model/data/model"
import { DEFAULT_LAYERS, LAYER_IDS, projectGraph } from "@/features/graph/model/data/projection"
import { generateSampleSnapshot } from "@/features/graph/model/data/sample"
import { DEFAULT_ASPECT } from "@/features/graph/model/layout/auto"
import { DEFAULT_PRIVILEGED_LINKS, PRIVILEGED_LINK_MODES } from "@/features/graph/model/views/flow"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import {
  getHybridPrefSync,
  readLocalJsonPref,
  setHybridPref,
  writeLocalJsonPref,
} from "@/platform/prefs/uiPrefs"
import { lastingWatch } from "@/platform/ws/lastingWatch"
import { acquireScope, releaseScope } from "@/platform/scope/useScope"

export const VIEW_MODES = ["network", "flow", "tiers", "bus"]
/** Layer toggles each view follows (the rest it reads its own way). */
export const VIEW_LAYERS = Object.freeze({
  network: LAYER_IDS,
  flow: ["direct"],
  tiers: [],
  bus: [],
})
export const GROUP_MODES = ["auto", "none", "host", "session"]
export const EDGE_STYLES = ["orthogonal", "straight", "curved"]
const VIEW_CHANNEL_MODE = { flow: "inline", tiers: "node", bus: "node" }
/** Size of an opened node, and the least it can be made. */
export const OPEN_SIZE = Object.freeze({
  creature: { width: 460, height: 560 },
  channel: { width: 440, height: 480 },
})
export const OPEN_MIN = Object.freeze({ width: 320, height: 300 })
export const AUTO_COLLAPSE_CREATURES = 24
const PREFS_KEY = "kt.graph.prefs.v1"
const POSITIONS_KEY = "kt.graph.positions.v1"
const SCOPES_KEY = "kt.graph.scopes.v1"
const OPENED_KEY = "kt.graph.opened.v1"

const _factories = new Map()

/** Snap an aspect ratio to 2^(k/4) steps (about ±9%), clamped to [1/4, 4]. */
export function quantizeAspect(aspect) {
  const k = Math.round(Math.log2(aspect) * 4)
  return Math.round(2 ** (Math.max(-8, Math.min(8, k)) / 4) * 1000) / 1000
}

function defaultPrefs() {
  return {
    view: "network",
    groupBy: "auto",
    layers: { ...DEFAULT_LAYERS },
    channelMode: "node",
    edgeStyle: "orthogonal",
    minimap: false,
    privilegedLinks: DEFAULT_PRIVILEGED_LINKS,
  }
}

/** Resolve the view store for one surface (`key` = tab id or panel scope). */
export function useGraphViewStore(key = "default") {
  if (!_factories.has(key))
    _factories.set(
      key,
      defineStore(`graphView:${key}`, () => setupView(key)),
    )
  return _factories.get(key)()
}

function setupView(key) {
  const live = useGraphLiveStore()
  const { nameOf } = useSessionNames()
  const saved = { ...defaultPrefs(), ...(getHybridPrefSync(PREFS_KEY, null, { json: true }) || {}) }

  const sessionId = ref(readLocalJsonPref(SCOPES_KEY, {})?.[key] || null)
  const lockedSession = ref(false)
  const view = ref(VIEW_MODES.includes(saved.view) ? saved.view : "network")
  const edgeStyle = ref(EDGE_STYLES.includes(saved.edgeStyle) ? saved.edgeStyle : "orthogonal")
  const layoutInfo = ref(null)
  const groupBy = ref(GROUP_MODES.includes(saved.groupBy) ? saved.groupBy : "auto")
  const layers = ref(
    Object.fromEntries(
      LAYER_IDS.map((id) => [
        id,
        typeof saved.layers?.[id] === "boolean" ? saved.layers[id] : DEFAULT_LAYERS[id],
      ]),
    ),
  )
  const channelMode = ref(saved.channelMode === "inline" ? "inline" : "node")
  const minimap = ref(saved.minimap === true)
  const privilegedLinks = ref(
    PRIVILEGED_LINK_MODES.includes(saved.privilegedLinks)
      ? saved.privilegedLinks
      : DEFAULT_PRIVILEGED_LINKS,
  )
  const collapsed = ref(new Set())
  const search = ref("")
  const focusMode = ref(false)
  const selection = ref(null)
  const sample = ref(null)
  const layoutNonce = ref(0)
  // Opened nodes: id → {width, height, tab}.
  const opened = ref(readLocalJsonPref(OPENED_KEY, {})?.[key] || {})
  const viewportAspect = ref(DEFAULT_ASPECT)
  // The canvas in px, null before it is measured.
  const viewportSize = shallowRef(null)
  const overrides = ref(readLocalJsonPref(POSITIONS_KEY, {}) || {})

  lastingWatch(
    [
      view,
      groupBy,
      () => JSON.stringify(layers.value),
      channelMode,
      edgeStyle,
      minimap,
      privilegedLinks,
    ],
    () => {
      setHybridPref(
        PREFS_KEY,
        {
          view: view.value,
          groupBy: groupBy.value,
          layers: layers.value,
          channelMode: channelMode.value,
          edgeStyle: edgeStyle.value,
          minimap: minimap.value,
          privilegedLinks: privilegedLinks.value,
        },
        { json: true },
      )
    },
  )

  const sampleModel = computed(() =>
    sample.value ? buildGraphModel(generateSampleSnapshot(sample.value)) : null,
  )
  // One text, so a new list with the same names leaves the graph as it is.
  const names = computed(() =>
    JSON.stringify(live.model.sessions.map((s) => nameOf(s.id, { given: [s.name] }) || s.name)),
  )
  /** The live graph, with its sessions called as in every list. */
  const named = computed(() => {
    const called = JSON.parse(names.value)
    const sessions = live.model.sessions.map((s, i) => ({ ...s, name: called[i] }))
    return { ...live.model, sessions }
  })
  const model = computed(() => sampleModel.value || named.value)
  const index = computed(() => indexModel(model.value))
  const isSample = computed(() => !!sample.value)

  lastingWatch(opened, (now) => {
    const there = indexModel(live.model)
    const kept = Object.entries(now).filter(([id]) => there.has(id))
    const { [key]: _before, ...others } = readLocalJsonPref(OPENED_KEY, {}) || {}
    const mine = kept.length ? { [key]: Object.fromEntries(kept) } : {}
    writeLocalJsonPref(OPENED_KEY, { ...others, ...mine })
  })

  // The conversations of opened nodes are kept while another view or page is shown, with the
  // place the reader was at and what is attached to their drafts.
  const read = computed(() => {
    const there = indexModel(live.model)
    const ids = Object.keys(opened.value).map((id) => there.get(id)?.item.sessionId)
    return JSON.stringify([...new Set(ids.filter(Boolean))].sort())
  })
  lastingWatch(
    read,
    (now, before = "[]") => {
      const [mine, was] = [JSON.parse(now), JSON.parse(before)]
      for (const id of mine) if (!was.includes(id)) acquireScope(id)
      for (const id of was) if (!mine.includes(id)) releaseScope(id)
    },
    { immediate: true },
  )

  const effectiveSessionId = computed(() => {
    const id = sessionId.value
    if (!id) return null
    return model.value.sessions.some((s) => s.id === id) ? id : null
  })

  const focusId = computed(() => {
    const sel = selection.value
    if (!focusMode.value || !sel || sel.kind === "edge") return null
    return sel.id
  })

  // Large scopes open as an overview: every group starts collapsed, the user expands one.
  // While a scope is open only the group of a session that joins it starts collapsed.
  let known = new Set()
  lastingWatch(
    [effectiveSessionId, sample, groupBy, () => model.value.sessions.length],
    ([id, data, by, count], [idBefore, dataBefore, byBefore, countBefore] = []) => {
      const scoped = projectGraph(model.value, {
        sessionId: effectiveSessionId.value,
        groupBy: groupBy.value,
      })
      const big = scoped.stats.creatures > AUTO_COLLAPSE_CREATURES && scoped.groups.length > 1
      const ids = scoped.groups.map((g) => g.id)
      const stays = countBefore > 0 && id === idBefore && data === dataBefore && by === byBefore
      const closing = big ? ids.filter((g) => !stays || (!id && !known.has(g))) : []
      collapsed.value = new Set(stays ? [...collapsed.value, ...closing] : closing)
      known = new Set(ids)
    },
    { immediate: true },
  )

  const projection = computed(() =>
    projectGraph(model.value, {
      sessionId: effectiveSessionId.value,
      groupBy: groupBy.value,
      // Network follows every toggle; Flow, Tiers and Bus read channels and
      // privileged memberships their own way, and only Flow draws direct links.
      layers:
        view.value === "network"
          ? layers.value
          : {
              ...layers.value,
              channels: true,
              lineage: false,
              buds: false,
              privilegedListen: true,
              privilegedSend: true,
              direct: view.value === "flow" && layers.value.direct,
            },
      channelMode: VIEW_CHANNEL_MODE[view.value] || channelMode.value,
      collapsed: view.value === "bus" || view.value === "tiers" ? new Set() : collapsed.value,
      search: search.value,
      focusId: focusId.value,
    }),
  )

  const selected = computed(() => {
    const sel = selection.value
    if (!sel) return null
    if (sel.kind === "group") {
      const group = projection.value.groups.find((g) => g.id === sel.id)
      return group ? { kind: "group", item: group } : null
    }
    const entry = index.value.get(sel.id)
    if (entry) return entry
    const aggregate = projection.value.edges.find((e) => e.id === sel.id)
    if (!aggregate) return sel.item ? { kind: sel.kind, item: sel.item } : null
    if (aggregate.memberIds?.length === 1) {
      const original = index.value.get(aggregate.memberIds[0])
      if (original) return original
    }
    return { kind: "edge", item: aggregate }
  })

  const overrideKey = computed(
    () => `${view.value}|${effectiveSessionId.value || "*"}|${projection.value.groupBy}`,
  )
  const storedOverrides = computed(() => overrides.value[overrideKey.value] || {})
  // Positions of nodes being dragged right now; they win over stored ones so
  // group backdrops and edges follow the drag live.
  const dragPositions = ref({})
  const positionOverrides = computed(() => ({ ...storedOverrides.value, ...dragPositions.value }))

  function setDragPositions(positions) {
    dragPositions.value = positions || {}
  }

  function isMoved(id) {
    return !!positionOverrides.value[id]
  }

  function setLayoutInfo(info) {
    layoutInfo.value = info
  }

  /** Record the canvas shape; stepped so a small resize does not re-run the layout. */
  function setViewportSize(width, height) {
    if (!(width > 0) || !(height > 0)) return
    viewportSize.value = { width, height }
    const stepped = quantizeAspect(width / height)
    if (stepped !== viewportAspect.value) viewportAspect.value = stepped
  }

  function setSession(id, { lock = false } = {}) {
    sessionId.value = id || null
    lockedSession.value = lock
    selection.value = null
    if (lock) return
    const { [key]: _before, ...others } = readLocalJsonPref(SCOPES_KEY, {}) || {}
    writeLocalJsonPref(SCOPES_KEY, id ? { ...others, [key]: id } : others)
  }

  /** Select by id; `item` carries a view-built edge (e.g. a Flow handoff) the model does not index. */
  function select(kind, id, item = null) {
    selection.value = kind && id ? { kind, id, item } : null
  }

  function toggleCollapse(groupId) {
    const next = new Set(collapsed.value)
    if (next.has(groupId)) next.delete(groupId)
    else next.add(groupId)
    collapsed.value = next
  }

  function toggleLayer(name) {
    layers.value = { ...layers.value, [name]: !layers.value[name] }
  }

  /** Store final positions for one or more nodes ({id: {x, y}}) in one write. */
  function rememberPositions(shown) {
    const positions = placing ? placing(shown) : shown
    const key = overrideKey.value
    const bucket = { ...(overrides.value[key] || {}) }
    for (const [id, p] of Object.entries(positions)) bucket[id] = { x: p.x, y: p.y, parent: null }
    overrides.value = { ...overrides.value, [key]: bucket }
    writeLocalJsonPref(POSITIONS_KEY, overrides.value)
  }

  // The view on screen turns a place as shown into the place of the closed node.
  let placing = null
  function setPlacing(fn) {
    placing = fn
  }

  /** Open a node on a tab; `room` is the largest size that can be read on the canvas. */
  function openNode(id, kind, tab = "chat", room = OPEN_SIZE[kind]) {
    const size = {
      width: Math.max(OPEN_MIN.width, Math.min(OPEN_SIZE[kind].width, room.width)),
      height: Math.max(OPEN_MIN.height, Math.min(OPEN_SIZE[kind].height, room.height)),
    }
    opened.value = { ...opened.value, [id]: { ...size, ...opened.value[id], tab } }
  }

  function closeNode(id) {
    const { [id]: _closed, ...rest } = opened.value
    opened.value = rest
  }

  /** A node has another id: it keeps its place, and stays open and selected. */
  function renameNode(before, id) {
    const carried = (kept) => {
      const { [before]: own, ...rest } = kept
      return own ? { ...rest, [id]: own } : kept
    }
    opened.value = carried(opened.value)
    overrides.value = Object.fromEntries(
      Object.entries(overrides.value).map(([where, places]) => [where, carried(places)]),
    )
    writeLocalJsonPref(POSITIONS_KEY, overrides.value)
    if (selection.value?.id === before) selection.value = { ...selection.value, id }
  }

  function sizeNode(id, { width, height }) {
    const size = {
      width: Math.max(OPEN_MIN.width, width),
      height: Math.max(OPEN_MIN.height, height),
    }
    opened.value = { ...opened.value, [id]: { ...opened.value[id], ...size } }
  }

  function rememberPosition(nodeId, position) {
    rememberPositions({ [nodeId]: position })
  }

  function setMinimap(on) {
    minimap.value = !!on
  }

  function relayout() {
    const next = { ...overrides.value }
    delete next[overrideKey.value]
    overrides.value = next
    writeLocalJsonPref(POSITIONS_KEY, next)
    layoutNonce.value += 1
  }

  return {
    sessionId,
    lockedSession,
    view,
    groupBy,
    layers,
    channelMode,
    edgeStyle,
    layoutInfo,
    minimap,
    privilegedLinks,
    collapsed,
    search,
    focusMode,
    selection,
    sample,
    layoutNonce,
    viewportAspect,
    viewportSize,
    model,
    index,
    isSample,
    effectiveSessionId,
    projection,
    selected,
    positionOverrides,
    dragPositions,
    setDragPositions,
    opened,
    openNode,
    closeNode,
    renameNode,
    sizeNode,
    setPlacing,
    isMoved,
    setSession,
    setLayoutInfo,
    setViewportSize,
    select,
    toggleCollapse,
    toggleLayer,
    rememberPosition,
    rememberPositions,
    setMinimap,
    relayout,
  }
}
