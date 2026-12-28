/** The lines the user marks in a Monaco editor, and the buttons that lie beside them. */

import { shallowRef } from "vue"

import { quoteLines } from "@/features/files/reference/fileReference"
import { ownAction } from "@/features/editor/editorLife"

const SETTLES_MS = 120

/**
 * `onMark(mark)` is told `{from, to, quote}` with `quote()` giving what stands
 * there, or null. `onAsk(mark)`, when given, answers Ctrl+I and the entry `label` of the
 * editor's menu; without marked lines the line of the cursor is marked first.
 * Put the buttons into `el` while `marked` holds a mark.
 */
export function useLineMark({ onMark = () => {}, onAsk, label }) {
  const el = shallowRef(null)
  const marked = shallowRef(null)
  let editor = null
  let timer = null
  let at = null
  let current = null

  const widget = {
    getId: () => "kt.mark",
    getDomNode: () => el.value,
    getPosition: () => at,
    suppressMouseDown: true,
  }

  function forget() {
    clearTimeout(timer)
    marked.value = at = current = null
  }

  /** Take over the selection; one that is still being drawn has no buttons yet. */
  function read(selection) {
    forget()
    editor.layoutContentWidget(widget)
    if (!selection || selection.isEmpty()) return onMark(null)
    const from = selection.startLineNumber
    const last = selection.endLineNumber
    // A selection that ends before a line's first character does not hold that line.
    const to = selection.endColumn === 1 ? Math.max(from, last - 1) : last
    const model = editor.getModel()
    const lineAt = (n) => (n <= model.getLineCount() ? model.getLineContent(n) : "")
    const quote = () =>
      model.isDisposed() ? { text: "", cut: false } : quoteLines(lineAt, from, to)
    const mark = (current = { from, to, quote })
    onMark(mark)
    timer = setTimeout(() => {
      marked.value = mark
      const upwards = selection.getDirection() === 1
      at = { position: selection.getPosition(), preference: upwards ? [1, 2] : [2, 1] }
      editor.layoutContentWidget(widget)
    }, SETTLES_MS)
  }

  function ask() {
    if (!current) {
      const line = editor.getPosition().lineNumber
      const endColumn = editor.getModel().getLineMaxColumn(line)
      if (endColumn === 1) return
      editor.setSelection({
        startLineNumber: line,
        startColumn: 1,
        endLineNumber: line,
        endColumn,
      })
    }
    onAsk(current)
  }

  function attach(monaco, target) {
    editor = target
    el.value = document.createElement("div")
    // The editor keeps it inside by its width, here with the scroll bar left free; what has
    // no room beside the rest goes below.
    el.value.style.width = "max-content"
    el.value.style.boxSizing = "border-box"
    el.value.style.paddingRight = `${target.getLayoutInfo().verticalScrollbarWidth}px`
    editor.addContentWidget(widget)
    editor.onDidChangeCursorSelection(({ selection }) => read(selection))
    if (!onAsk) return
    ownAction(editor, {
      id: "kt.askAbout",
      label,
      keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyI],
      contextMenuGroupId: "navigation",
      run: ask,
    })
  }

  return { el, marked, attach, clear: () => editor && read(null), forget }
}
