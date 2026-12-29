/**
 * Pointer-drag state machine for the macro tab-group split surface: a tab dragged
 * with the pointer (avatar, strip gap, split-edge tint) and a session window dragged
 * over the main window (hover and release notices from the shell), driving the
 * singleton ``tabs`` store.
 *
 * Drop targets: a tab strip → the slot under the pointer; a group's content →
 * center moves into the group, an edge band splits it; outside the window → pop
 * the tab out into a window of its own when it can. While a session tab is dragged
 * the shell shows a tab-sized chip that follows the pointer (`popout_chip`).
 *
 * Module-scoped state is intentional: a drag from group A must tint group B.
 */
import { ref } from "vue"

import {
  DEFAULT_TAB_WIDTH,
  stripContentX,
  stripGroupOf,
  stripInsertionIndex,
} from "@/features/shell/tabs/strip/tabStripLayout"
import { useTabsStore } from "@/state/tabs/tabs"
import { openSessionScopeAt } from "@/features/attention/attentionNavigation"
import {
  dockPopoutWindow,
  ghostPopoutWindow,
  popoutChip,
  popoutWindowsSupported,
} from "@/platform/desktop/hostBridge"
import { dragOutPosition, ghostTransition, popOutSession } from "@/features/shell/popout/popout"
import { edgeOf } from "@/features/shell/tabs/strip/dropEdge"
import { ownPx } from "@/platform/device/pageZoom"

const GRAB_THRESHOLD = 4
const GRABBING_CLASS = "kt-tab-dragging"

// { srcGroupId, tab } | null  — the tab id being dragged + its origin.
const _dragState = ref(null)
// { id, groupId, title, icon, active, width, height, grabX, grabY, x, y, visible } | null
const _avatar = ref(null)
// Width of the tab being dragged in this window.
let _dragWidth = DEFAULT_TAB_WIDTH
// { groupId, edge } | null  — which group/edge the pointer is over.
const _hoverState = ref(null)
// { groupId, scope, width, items, row, draggedId, index } | null — the strip under the pointer;
// items are strip content coordinates, row the strip's current viewport rect.
const _stripHover = ref(null)
// True while a drop's new order renders: tab transitions are off.
const _settling = ref(false)
let _settleFrame = 0
// Registered strips: group id → { measure, row }.
const _strips = new Map()
// Session window last ghosted by a drag over the strips, or null.
let _ghostScope = null

// Pointer drag: pending press, active pointer + capture element, info, position state.
let _pending = null
let _pointerId = null
let _captureEl = null
let _dragInfo = null
let _outside = false
let _ignoreClick = false
let _ignoreClickTimer = 0
let _watching = false
// popout_chip: null = not asked yet, true/false = the shell's answer for this session.
let _chipSupported = null
// The current drag has a chip (warmed up or shown).
let _chipActive = false
// Chip spec without `visible`, kept for the drag.
let _chipBase = null
// The drag's chip style has been taken from the avatar (or tried once).
let _chipStyled = false
// popout_chip calls run one after another: the shell runs its commands concurrently.
let _chipQueue = Promise.resolve()

function _isTransparent(color) {
  if (!color || color === "transparent") return true
  const alpha = /rgba?\([^)]*[,\/]\s*([\d.]+)\s*\)$/.exec(color)
  return alpha ? Number(alpha[1]) === 0 : false
}

function _styleOf(el) {
  const cs = getComputedStyle(el)
  const background = _isTransparent(cs.backgroundColor)
    ? getComputedStyle(document.body).backgroundColor
    : cs.backgroundColor
  let icon = {}
  for (const child of el.querySelectorAll("*")) {
    const style = getComputedStyle(child)
    const mask =
      style.maskImage && style.maskImage !== "none" ? style.maskImage : style.webkitMaskImage
    if (mask && mask !== "none") {
      icon = { iconMask: mask, iconColor: style.color }
      break
    }
  }
  return {
    background,
    color: cs.color,
    border: `${cs.borderTopWidth} ${cs.borderTopStyle} ${cs.borderTopColor}`,
    radius: cs.borderRadius,
    font: `${cs.fontSize} ${cs.fontFamily}`,
    ...icon,
  }
}

function _chipSpec(el) {
  return {
    title: _dragInfo.title,
    width: _avatar.value.width,
    height: _avatar.value.height,
    grabX: _dragInfo.grabX,
    grabY: _dragInfo.grabY,
    style: _styleOf(el),
  }
}

function _sendChip(spec) {
  if (_chipSupported === false) return
  _chipQueue = _chipQueue
    .then(() => (_chipSupported === false ? false : popoutChip(spec)))
    .then((ok) => {
      _chipSupported = ok
    })
}

function _swallowNextClick() {
  _ignoreClick = true
  if (_ignoreClickTimer) clearTimeout(_ignoreClickTimer)
  _ignoreClickTimer = setTimeout(() => {
    _ignoreClickTimer = 0
    _ignoreClick = false
  }, 0)
}

function _attachIdIn(items, scope) {
  const id = `attach:${scope}`
  return items?.some((item) => item.id === id) ? id : null
}

function _ghost(scope) {
  for (const [id, ghosted] of ghostTransition(_ghostScope, scope))
    void ghostPopoutWindow(id, ghosted)
  _ghostScope = scope
}

function _stopSettle() {
  if (_settleFrame && typeof cancelAnimationFrame === "function") cancelAnimationFrame(_settleFrame)
  _settleFrame = 0
}

/** Suppress tab transitions while the drop's new order renders. */
function _settle() {
  _settling.value = true
  _stopSettle()
  _settleFrame = requestAnimationFrame(() => {
    _settleFrame = requestAnimationFrame(() => {
      _settleFrame = 0
      _settling.value = false
    })
  })
}

function _isOutsideViewport(x, y) {
  return x < 0 || y < 0 || x > window.innerWidth || y > window.innerHeight
}

function _hitTest(x, y) {
  const el = document.elementFromPoint(x, y)
  const groupId = stripGroupOf(el)
  const strip = groupId ? _strips.get(groupId) : null
  if (strip) return { groupId, strip }
  const content = el?.closest?.("[data-tab-group-content]")
  if (!content) return {}
  return {
    groupId: content.getAttribute("data-tab-group-content"),
    rect: content.getBoundingClientRect(),
  }
}

function _updateStripHover(groupId, strip, clientX) {
  const row = strip.row()
  let hover = _stripHover.value
  if (!hover || hover.groupId !== groupId || hover.scope !== null || hover.width !== _dragWidth) {
    hover = { groupId, scope: null, width: _dragWidth, items: strip.measure(), row }
  }
  const draggedId = _dragState.value?.tab ?? null
  _stripHover.value = {
    ...hover,
    row,
    draggedId,
    index: stripInsertionIndex(hover.items, stripContentX(clientX, row), draggedId),
  }
}

function _moveDrag(ev) {
  const outside = _isOutsideViewport(ev.clientX, ev.clientY)
  const changed = outside !== _outside
  _outside = outside
  const a = _avatar.value
  if (a) _avatar.value = { ...a, x: ev.clientX, y: ev.clientY, visible: !outside }
  if (changed && _chipActive) {
    if (outside && !_chipStyled) {
      _chipStyled = true
      const avatarEl = document.querySelector('[data-test="tab-drag-avatar"]')
      if (avatarEl) _chipBase.style = _styleOf(avatarEl)
    }
    _sendChip({ ..._chipBase, visible: outside })
  }
  if (outside) {
    _hoverState.value = null
    _stripHover.value = null
    return
  }
  const hit = _hitTest(ev.clientX, ev.clientY)
  if (hit.strip) {
    _hoverState.value = null
    _updateStripHover(hit.groupId, hit.strip, ev.clientX)
    return
  }
  _stripHover.value = null
  if (hit.rect) {
    const edge = edgeOf(hit.rect, ev.clientX, ev.clientY)
    _hoverState.value = edge ? { groupId: hit.groupId, edge } : null
  } else {
    _hoverState.value = null
  }
}

function _dropInside() {
  const state = _dragState.value
  if (!state) return
  const tabs = useTabsStore()
  const content = _hoverState.value
  if (content?.edge) {
    if (content.edge === "center") {
      if (content.groupId === state.srcGroupId) return
      tabs.moveTabToGroup(state.srcGroupId, state.tab, content.groupId, -1)
      _settle()
      return
    }
    const direction =
      content.edge === "left" || content.edge === "right" ? "horizontal" : "vertical"
    const side = content.edge === "left" || content.edge === "top" ? "before" : "after"
    if (tabs.splitTabGroup(content.groupId, direction, side, state.tab, state.srcGroupId)) _settle()
    return
  }
  const hover = _stripHover.value
  if (!hover || hover.scope !== null || !tabs.tabGroups?.[hover.groupId]) return
  tabs.moveTabToGroup(state.srcGroupId, state.tab, hover.groupId, hover.index)
  _settle()
}

function _dropOutside(ev) {
  const info = _dragInfo
  const state = _dragState.value
  if (!info?.scope || !state || !popoutWindowsSupported()) return
  const position = dragOutPosition(ev)
  void popOutSession(info.scope, info.title, position).then((opened) => {
    if (opened) useTabsStore().closeTab(state.tab)
  })
}

function _beginDrag(ev) {
  const press = _pending
  _pending = null
  _dragState.value = { srcGroupId: press.groupId, tab: press.tab }
  _dragInfo = {
    scope: press.info?.scope ?? null,
    title: press.info?.title ?? press.tab,
    grabX: press.grabX,
    grabY: press.grabY,
  }
  const rect = press.el?.getBoundingClientRect?.()
  const width = rect?.width > 0 ? rect.width : DEFAULT_TAB_WIDTH
  const height = rect?.height > 0 ? rect.height : 32
  _dragWidth = ownPx(width)
  _avatar.value = {
    id: press.tab,
    groupId: press.groupId,
    title: _dragInfo.title,
    icon: press.info?.icon ?? "",
    active: Boolean(press.info?.active),
    width,
    height,
    grabX: press.grabX,
    grabY: press.grabY,
    x: ev.clientX,
    y: ev.clientY,
    visible: true,
  }
  _pointerId = press.pointerId
  _captureEl = press.el ?? null
  _outside = false
  _chipActive = false
  _chipBase = null
  _chipStyled = false
  if (_dragInfo.scope && popoutWindowsSupported() && _chipSupported !== false) {
    _chipBase = _chipSpec(press.el)
    _chipActive = true
    _sendChip({ ..._chipBase, visible: false })
  }
  if (_captureEl?.setPointerCapture && _pointerId != null) {
    try {
      _captureEl.setPointerCapture(_pointerId)
    } catch {
      /* swallow */
    }
  }
  _captureEl?.addEventListener?.("lostpointercapture", _onLostCapture)
  try {
    document.documentElement?.classList.add(GRABBING_CLASS)
  } catch {
    /* swallow */
  }
  _moveDrag(ev)
}

function _endDrag({ keepCapture = false } = {}) {
  const el = _captureEl
  const pointer = _pointerId
  _pending = null
  _dragState.value = null
  _hoverState.value = null
  _stripHover.value = null
  _avatar.value = null
  _dragInfo = null
  _outside = false
  _pointerId = null
  _captureEl = null
  _dragWidth = DEFAULT_TAB_WIDTH
  _unlistenWindow()
  if (_chipActive) {
    _chipActive = false
    _chipBase = null
    _chipStyled = false
    _sendChip(null)
  }
  try {
    document.documentElement?.classList.remove(GRABBING_CLASS)
  } catch {
    /* swallow */
  }
  if (!el) return
  el.removeEventListener?.("lostpointercapture", _onLostCapture)
  if (keepCapture || pointer == null) return
  try {
    el.releasePointerCapture?.(pointer)
  } catch {
    /* swallow */
  }
}

function _onLostCapture() {
  if (_dragState.value) _endDrag({ keepCapture: true })
}

function _onPointerMove(ev) {
  if (_pending && ev.pointerId === _pending.pointerId) {
    if (Math.hypot(ev.clientX - _pending.x, ev.clientY - _pending.y) < GRAB_THRESHOLD) return
    _beginDrag(ev)
    return
  }
  if (!_dragState.value || ev.pointerId !== _pointerId) return
  if ((ev.buttons & 1) === 0) {
    _endDrag()
    return
  }
  _moveDrag(ev)
}

function _onPointerUp(ev) {
  if (_pending && ev.pointerId === _pending.pointerId) {
    _pending = null
    _unlistenWindow()
    return
  }
  if (!_dragState.value || ev.pointerId !== _pointerId) return
  _swallowNextClick()
  if (_isOutsideViewport(ev.clientX, ev.clientY)) {
    _dropOutside(ev)
    _endDrag()
    return
  }
  _moveDrag(ev)
  _dropInside()
  _endDrag()
}

function _onPointerCancel(ev) {
  if (_pending && ev.pointerId === _pending.pointerId) {
    _pending = null
    _unlistenWindow()
    return
  }
  if (_dragState.value && ev.pointerId === _pointerId) _endDrag()
}

function _onKeyDown(ev) {
  if (ev.key !== "Escape") return
  if (!_dragState.value && !_pending) return
  ev.preventDefault()
  ev.stopPropagation()
  if (_dragState.value) _endDrag()
  else {
    _pending = null
    _unlistenWindow()
  }
}

function _onWindowBlur(ev) {
  const target = ev?.target
  if (target && target !== window && typeof target.nodeType === "number") return
  if (_dragState.value) {
    _endDrag()
    return
  }
  if (_pending) {
    _pending = null
    _unlistenWindow()
  }
}

function _onContextMenu(ev) {
  if (!_dragState.value) return
  ev.preventDefault()
  ev.stopPropagation()
  _endDrag()
}

/** WebKit starts a selection from a pressed tab, though no text of the tab can be selected. */
function _onSelectStart(ev) {
  ev.preventDefault()
}

function _listenWindow() {
  if (_watching || typeof window === "undefined") return
  _watching = true
  window.addEventListener("pointermove", _onPointerMove, true)
  window.addEventListener("pointerup", _onPointerUp, true)
  window.addEventListener("pointercancel", _onPointerCancel, true)
  window.addEventListener("keydown", _onKeyDown, true)
  window.addEventListener("blur", _onWindowBlur)
  window.addEventListener("contextmenu", _onContextMenu, true)
  window.addEventListener("selectstart", _onSelectStart, true)
}

function _unlistenWindow() {
  if (!_watching || typeof window === "undefined") return
  _watching = false
  window.removeEventListener("pointermove", _onPointerMove, true)
  window.removeEventListener("pointerup", _onPointerUp, true)
  window.removeEventListener("pointercancel", _onPointerCancel, true)
  window.removeEventListener("keydown", _onKeyDown, true)
  window.removeEventListener("blur", _onWindowBlur)
  window.removeEventListener("contextmenu", _onContextMenu, true)
  window.removeEventListener("selectstart", _onSelectStart, true)
}

export function useSplitDrag() {
  const tabs = useTabsStore()
  function isHoveringEdgeOf(groupId) {
    return _hoverState.value && _hoverState.value.groupId === groupId
      ? _hoverState.value.edge
      : null
  }

  function onTabPointerDown(ev, groupId, tab, info = null) {
    if (!groupId || !tab || ev?.button !== 0) return
    if (ev.pointerType !== "mouse" && ev.pointerType !== "pen") return
    if (_pending || _dragState.value) return
    if (ev.target?.closest?.("button")) return
    const el = ev.currentTarget ?? null
    const rect = el?.getBoundingClientRect?.()
    _pending = {
      pointerId: ev.pointerId ?? null,
      x: ev.clientX,
      y: ev.clientY,
      groupId,
      tab,
      info,
      el,
      grabX: ev.clientX - (rect?.left ?? 0),
      grabY: ev.clientY - (rect?.top ?? 0),
    }
    _listenWindow()
  }

  function consumeClick() {
    if (!_ignoreClick) return false
    _ignoreClick = false
    if (_ignoreClickTimer) clearTimeout(_ignoreClickTimer)
    _ignoreClickTimer = 0
    return true
  }

  function registerStrip(groupId, measure, row) {
    const entry = { measure, row }
    _strips.set(groupId, entry)
    return () => {
      if (_strips.get(groupId) === entry) _strips.delete(groupId)
    }
  }

  function _stripAt(x, y) {
    const groupId = stripGroupOf(document.elementFromPoint(x, y))
    const strip = groupId ? _strips.get(groupId) : null
    return strip ? { groupId, strip } : null
  }

  function _clearWindowHover() {
    _stripHover.value = null
    _ghost(null)
  }

  function onPopoutHover(detail) {
    const scope = detail?.scope
    if (!scope) return
    if (_dragState.value && _dragInfo?.scope === scope) return
    const hit =
      typeof detail.x === "number" && typeof detail.y === "number"
        ? _stripAt(detail.x, detail.y)
        : null
    if (!hit) {
      if (_stripHover.value?.scope === scope) _clearWindowHover()
      else _ghost(null)
      return
    }
    _ghost(scope)
    const row = hit.strip.row()
    let hover = _stripHover.value
    if (!hover || hover.groupId !== hit.groupId || hover.scope !== scope) {
      hover = {
        groupId: hit.groupId,
        scope,
        width: DEFAULT_TAB_WIDTH,
        items: hit.strip.measure(),
        row,
      }
    }
    const draggedId = _attachIdIn(hover.items, scope)
    _stripHover.value = {
      ...hover,
      row,
      draggedId,
      index: stripInsertionIndex(hover.items, stripContentX(detail.x, row), draggedId),
    }
  }

  function onPopoutRelease(detail) {
    const scope = detail?.scope
    if (!scope) return
    if (_dragState.value && _dragInfo?.scope === scope) return
    const hover = _stripHover.value
    const hit =
      typeof detail.x === "number" && typeof detail.y === "number"
        ? _stripAt(detail.x, detail.y)
        : null
    if (!hit) {
      _clearWindowHover()
      return
    }
    const row = hit.strip.row()
    const x = stripContentX(detail.x, row)
    let index
    if (hover && hover.scope === scope && hover.groupId === hit.groupId) {
      index = stripInsertionIndex(hover.items, x, hover.draggedId)
    } else {
      const items = hit.strip.measure()
      index = stripInsertionIndex(items, x, _attachIdIn(items, scope))
    }
    _clearWindowHover()
    openSessionScopeAt(scope, hit.groupId, index)
    _settle()
    void dockPopoutWindow(scope)
  }

  function onPopoutReturn(scope) {
    if (!scope) return
    if (_stripHover.value?.scope === scope) _stripHover.value = null
    if (_ghostScope === scope) _ghostScope = null
  }

  return {
    dragging: _dragState,
    hoverEdge: _hoverState,
    stripHover: _stripHover,
    settling: _settling,
    avatar: _avatar,
    isHoveringEdgeOf,
    onTabPointerDown,
    consumeClick,
    registerStrip,
    onPopoutHover,
    onPopoutRelease,
    onPopoutReturn,
  }
}

/** Reset the module-scoped drag state. Tests only. */
export function _resetForTests() {
  _endDrag({ keepCapture: true })
  if (_ignoreClickTimer) clearTimeout(_ignoreClickTimer)
  _ignoreClickTimer = 0
  _ignoreClick = false
  _chipSupported = null
  _chipActive = false
  _chipBase = null
  _chipStyled = false
  _chipQueue = Promise.resolve()
  _stopSettle()
  _settling.value = false
  _strips.clear()
  _ghostScope = null
}

/** Group ids with a registered strip. Tests only. */
export function _registeredStripIds() {
  return [..._strips.keys()]
}
