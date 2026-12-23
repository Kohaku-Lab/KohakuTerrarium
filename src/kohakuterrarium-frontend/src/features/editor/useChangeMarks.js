/** Lines of a Monaco editor that somebody else changed: their colour, and a strip below one of them. */

import { shallowRef } from "vue"

const LINE_DECORATIONS = 4

/**
 * `show(marks, openId)` colours `marks` (`{id, from, to}`, `to` before `from` where
 * lines are gone) and opens the strip `el` below the one with `openId`. `onPick(id)` is a
 * click on the edge of a mark. The strip is as high as what is put into it.
 */
export function useChangeMarks({ onPick }) {
  const el = shallowRef(null)
  let editor = null
  let colored = null
  let marks = []
  let zone = null
  let zoneId = null
  const sizes = new ResizeObserver(() => fit())

  function fit() {
    const height = el.value?.offsetHeight || 0
    if (!zone || !editor || zone.heightInPx === height) return
    zone.heightInPx = height
    editor.changeViewZones((zones) => zones.layoutZone(zoneId))
  }

  function attach(target) {
    editor = target
    colored = editor.createDecorationsCollection([])
    editor.onMouseDown(({ target: at }) => {
      if (at.type !== LINE_DECORATIONS || !at.position) return
      const line = at.position.lineNumber
      const mark = marks.find(({ from, to }) =>
        to < from ? line === Math.max(to, 1) : line >= from && line <= to,
      )
      if (mark) onPick(mark.id)
    })
  }

  function decoration({ from, to }) {
    const isGone = to < from
    const last = isGone ? Math.max(to, 1) : to
    return {
      range: {
        startLineNumber: isGone ? last : from,
        startColumn: 1,
        endLineNumber: last,
        endColumn: 1,
      },
      options: {
        isWholeLine: true,
        className: isGone ? undefined : "kt-editor-change",
        linesDecorationsClassName: !isGone
          ? "kt-editor-change-edge"
          : to < 1
            ? "kt-editor-gone-edge kt-editor-gone-edge--top"
            : "kt-editor-gone-edge",
      },
    }
  }

  function closeStrip(zones) {
    if (zoneId !== null) zones.removeZone(zoneId)
    sizes.disconnect()
    zone = zoneId = null
    el.value = null
  }

  function show(next, openId) {
    if (!editor) return
    marks = next
    colored.set(marks.map(decoration))
    const open = marks.find((mark) => mark.id === openId)
    const after = open && Math.max(open.to, 0)
    if (open && zone?.afterLineNumber === after && zone.key === open.id) return
    editor.changeViewZones((zones) => {
      closeStrip(zones)
      if (!open) return
      const domNode = document.createElement("div")
      domNode.className = "kt-editor-strip"
      const inner = document.createElement("div")
      domNode.append(inner)
      // The editor would take a press on the strip for one on its text.
      for (const press of ["pointerdown", "mousedown"])
        inner.addEventListener(press, (e) => e.stopPropagation())
      zone = {
        key: open.id,
        afterLineNumber: after,
        heightInPx: 32,
        domNode,
        suppressMouseDown: true,
      }
      zoneId = zones.addZone(zone)
      el.value = inner
      sizes.observe(inner)
    })
  }

  /** Bring the mark `id` into view. */
  function reveal(id) {
    const mark = marks.find((one) => one.id === id)
    if (mark) editor?.revealLinesInCenterIfOutsideViewport(Math.max(mark.to, 1), mark.from)
  }

  return { el, attach, show, reveal, forget: () => sizes.disconnect() }
}
