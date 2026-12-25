/** What Monaco keeps after an editor is gone, and how the page of that editor stays out of it. */

/**
 * Give `editor` an action, with its keys in this editor only; it goes with the editor.
 *
 * `addCommand` of Monaco answers its keys in every editor of the page, and both it and
 * `addAction` keep what they call after the editor is gone.
 */
export function ownAction(editor, action) {
  const added = editor.addAction(action)
  editor.onDidDispose(() => added.dispose())
}

/** End `editor`. Monaco remembers the element of the last one used: it leaves its page here. */
export function endEditor(editor) {
  const element = editor.getContainerDomNode()
  editor.dispose()
  element.remove()
}
