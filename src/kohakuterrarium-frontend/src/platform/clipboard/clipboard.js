// Text copy that works on any address: browsers offer `navigator.clipboard`
// only on HTTPS and localhost, not on a plain-HTTP LAN address.

/**
 * Copy `text` to the clipboard. Call it from a click or key handler. Throws
 * when the browser refuses.
 */
export async function copyText(text) {
  const value = String(text ?? "")
  const clipboard = globalThis.navigator?.clipboard
  if (clipboard?.writeText) {
    try {
      await clipboard.writeText(value)
      return
    } catch {
      /* refused here; the document command may still be allowed */
    }
  }
  if (!copyWithCommand(value)) throw new Error("the clipboard is unavailable")
}

/** Copy through a selected off-screen field, then give focus back. */
function copyWithCommand(value) {
  if (typeof document === "undefined" || typeof document.execCommand !== "function") return false
  const focused = document.activeElement
  const field = document.createElement("textarea")
  field.value = value
  field.readOnly = true
  field.setAttribute("aria-hidden", "true")
  field.style.cssText = "position:fixed;top:0;left:-9999px;font-size:16px"
  // An open dialog keeps focus inside itself, so the field goes in there.
  const parent = focused?.closest?.('[role="dialog"]') || document.body
  parent.appendChild(field)
  try {
    field.focus({ preventScroll: true })
    field.setSelectionRange(0, value.length)
    return document.execCommand("copy")
  } catch {
    return false
  } finally {
    field.remove()
    focused?.focus?.({ preventScroll: true })
  }
}
