/** Files given to a box in which a message is written or edited: chosen, pasted or dropped. */

import { ref, watch } from "vue"

import { fitPicture, isPictureOver } from "@/features/chat/message/given/pictureFit.js"
import { validateAttachments } from "./chatAttachments.js"

/** The files a paste carries; a browser may give them as items only. */
function pastedFiles({ files, items }) {
  if (files?.length) return Array.from(files)
  return Array.from(items || [])
    .filter((item) => item.kind === "file")
    .map((item) => item.getAsFile())
    .filter(Boolean)
}

/** The files of a drop, and the names of the folders in it, which a page cannot read whole. */
function droppedFiles({ files, items } = {}) {
  const entries = Array.from(items || [])
    .filter((item) => item.kind === "file")
    .map((item) => item.webkitGetAsEntry?.())
  const isFolder = (index) => !!entries[index]?.isDirectory
  const all = Array.from(files || [])
  return {
    files: all.filter((_, index) => !isFolder(index)),
    folders: all.filter((_, index) => isFolder(index)).map((file) => file.name),
  }
}

/**
 * `box()` is the textarea and `draft()` lists what a paste belongs to: when it changes, files
 * still on their way are left out. While `closed()` nothing is taken. `attach(attachments)` gets
 * what was taken, `onError(error)` what was not. Optional: `rename(file, kind, source)`,
 * `pastedText(files)` with the text a paste of files writes at the caret instead of attaching,
 * and `limits()` with `maxAttachmentBytes` and `maxImageBytes`.
 *
 * `preparing` counts the files on their way: what is sent before they are there goes without them.
 */
export function useGivenFiles({
  box,
  draft,
  closed,
  attach,
  onError,
  rename = () => null,
  pastedText = () => "",
  limits = () => ({}),
}) {
  const preparing = ref(0)
  const dragOver = ref(false)
  let dragDepth = 0
  let revision = 0
  watch(
    () => [closed(), ...draft()],
    () => revision++,
    { flush: "sync" },
  )

  /** `kind` "image" takes pictures only; without it each file is what it is. */
  async function addFiles(files, asked, source = "file", isCurrent = () => true) {
    const kind = asked === "image" ? asked : undefined
    preparing.value += 1
    try {
      const named = await Promise.all(
        Array.from(files || []).map(
          async (file) => (await rename(file, kind || undefined, source)) || file,
        ),
      )
      if (!isCurrent()) return false
      const { maxImageBytes, maxAttachmentBytes } = limits()
      const fitted = await Promise.all(
        named.map((file) =>
          isPictureOver(file, kind, maxImageBytes) ? fitPicture(file, maxImageBytes) : file,
        ),
      )
      const taken = validateAttachments(fitted, { kind, maxAttachmentBytes, maxImageBytes })
      for (const error of taken.errors) onError(error)
      if (taken.attachments.length) attach(taken.attachments)
      return taken.attachments.length > 0
    } catch (error) {
      if (isCurrent() && !error?.silent) onError({ code: "read-failed", error })
      return false
    } finally {
      preparing.value -= 1
    }
  }

  async function onPaste(event) {
    if (event.defaultPrevented || closed() || !event.clipboardData) return
    const files = pastedFiles(event.clipboardData)
    const element = box()
    if (!files.length || !element) return
    event.preventDefault()
    const { value, selectionStart, selectionEnd } = element
    const before = revision
    const isCurrent = () =>
      box() === element && !closed() && revision === before && element.value === value
    let text = ""
    try {
      text = (await pastedText(files)) || ""
    } catch {
      // Without a text the files are attached.
    }
    if (!isCurrent()) return
    if (!text) return addFiles(files, undefined, "paste", isCurrent)
    element.setRangeText(text, selectionStart, selectionEnd, "end")
    element.dispatchEvent(new Event("input", { bubbles: true }))
  }

  const dragsFiles = (event) => Array.from(event.dataTransfer?.types || []).includes("Files")

  function onDragEnter(event) {
    if (!dragsFiles(event)) return
    event.preventDefault()
    if (closed()) return
    dragDepth += 1
    dragOver.value = true
  }
  function onDragLeave() {
    dragDepth = Math.max(0, dragDepth - 1)
    if (!dragDepth) dragOver.value = false
  }
  function onDragOver(event) {
    if (dragsFiles(event)) event.preventDefault()
  }
  function onDrop(event) {
    dragDepth = 0
    dragOver.value = false
    const { files, folders } = droppedFiles(event.dataTransfer)
    if (!files.length && !folders.length) return
    event.preventDefault()
    event.stopPropagation()
    if (closed()) return
    for (const name of folders) onError({ code: "folder", name })
    if (files.length) addFiles(files, undefined, "drop")
  }

  return { preparing, dragOver, addFiles, onPaste, onDragEnter, onDragLeave, onDragOver, onDrop }
}
