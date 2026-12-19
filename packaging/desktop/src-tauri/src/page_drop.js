// Turns files dragged in from other programs into the shell's file-drop events. Drags that
// start inside the page stay ordinary HTML5 drags.
;(() => {
  const FILES_OVER_FRAME = "kt:files-over-frame"

  const listsFiles = (event) => {
    const types = Array.from(event.dataTransfer?.types || [])
    // A picture dragged from a web page also lists "Files", next to its address and markup.
    const isWebPicture = types.includes("text/uri-list") && types.includes("text/html")
    return types.includes("Files") && !isWebPicture
  }

  if (window.top !== window) {
    // The page around a frame does not see a drag that enters the window over the frame.
    const report = (event) => listsFiles(event) && window.top.postMessage(FILES_OVER_FRAME, "*")
    window.addEventListener("dragenter", report, true)
    return
  }
  const bridge = window.chrome?.webview
  if (location.hostname !== "127.0.0.1" || !bridge?.postMessageWithAdditionalObjects) return

  // Lies over the page while files are dragged. A frame would keep the drag to itself, and a
  // drop on an element that was just replaced never reaches this script.
  const shield = document.createElement("div")
  shield.id = "kt-page-drop-shield"
  shield.style.cssText = "position: fixed; inset: 0; z-index: 2147483647"
  let filesOver = false
  let ownDragStart = null
  // The frame whose report raised the shield, until a file drag over the page confirms it.
  let reporter = null
  // Frames that reported files when nothing was dragged: their reports no longer raise the shield.
  const distrusted = new WeakSet()

  const isOwnDrag = () => !!ownDragStart && !ownDragStart.defaultPrevented
  const isFileDrag = (event) => !isOwnDrag() && listsFiles(event)
  const isEditable = (element) =>
    !!element?.closest?.("input, textarea, [contenteditable]:not([contenteditable='false'])")
  const pointOf = (event) => {
    const ratio = window.devicePixelRatio || 1
    return { x: event.clientX * ratio, y: event.clientY * ratio }
  }

  function announce(phase, point) {
    const detail = { phase, paths: [], ...point }
    window.dispatchEvent(new CustomEvent("kt:desktop-file-drop", { detail }))
  }

  function raiseShield() {
    if (!shield.isConnected) document.documentElement.append(shield)
  }

  // The frame of this page that `source` is or lies in, if any.
  function frameOf(source) {
    try {
      let frame = source === window ? null : source
      while (frame && frame.parent !== window) frame = frame.parent === frame ? null : frame.parent
      return frame
    } catch {
      return null
    }
  }

  // Raises the shield when a frame of the page reports files over it.
  function onFrameReport({ data, source }) {
    if (data !== FILES_OVER_FRAME || shield.isConnected) return
    const frame = frameOf(source)
    if (!frame || distrusted.has(frame)) return
    reporter = frame
    raiseShield()
  }

  function take(event) {
    event.preventDefault()
    event.stopImmediatePropagation()
  }

  function onDragMove(event) {
    if (!isFileDrag(event)) return
    reporter = null
    take(event)
    event.dataTransfer.dropEffect = "copy"
    const phase = filesOver ? "over" : "enter"
    filesOver = true
    raiseShield()
    announce(phase, pointOf(event))
  }

  function onDragLeave(event) {
    if (!filesOver) return
    take(event)
    if (!event.relatedTarget) endFileDrag()
  }

  function endFileDrag() {
    shield.remove()
    if (!filesOver) return
    filesOver = false
    announce("leave", { x: 0, y: 0 })
  }

  function onDrop(event) {
    if (!isFileDrag(event)) return
    take(event)
    endFileDrag()
    // Text: wry's handler fails on an object, and WebView2 then calls no later handler.
    const message = JSON.stringify({ ktFileDrop: pointOf(event) })
    try {
      bridge.postMessageWithAdditionalObjects(message, event.dataTransfer.files)
    } catch (error) {
      console.warn("The dropped items are not files on this computer.", error)
    }
  }

  // Keeps the WebView from opening a link or picture that no element accepted.
  function refuseUnhandled(event) {
    if (isOwnDrag() || event.defaultPrevented || isEditable(event.target)) return
    event.preventDefault()
    event.dataTransfer.dropEffect = "none"
  }

  // No pointer events arrive during a drag, so one means it ended, even without an end event.
  function onPointerEvent() {
    ownDragStart = null
    if (shield.isConnected) endFileDrag()
    if (reporter) distrusted.add(reporter)
    reporter = null
  }

  window.addEventListener("dragstart", (event) => (ownDragStart = event), true)
  window.addEventListener("dragend", () => (ownDragStart = null), true)
  window.addEventListener("pointermove", onPointerEvent, true)
  window.addEventListener("pointerdown", onPointerEvent, true)
  window.addEventListener("message", onFrameReport)

  window.addEventListener("dragenter", onDragMove, true)
  window.addEventListener("dragover", onDragMove, true)
  window.addEventListener("dragleave", onDragLeave, true)
  window.addEventListener("drop", onDrop, true)
  window.addEventListener("dragover", refuseUnhandled)
})()
