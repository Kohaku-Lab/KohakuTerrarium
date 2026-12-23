/** Compute which 25%-edge of a rectangle a cursor is in.
 *  ``edgeOf({left, top, width, height}, clientX, clientY)`` →
 *  ``"left" | "right" | "top" | "bottom" | "center" | null``.
 *
 *  Left/right take priority over top/bottom when the cursor is in a
 *  corner region (the user's intent is usually horizontal split when
 *  dragging side-to-side). Returns ``null`` only when the rect has
 *  no area (defensive against zero-size bubbles before mount). */
export function edgeOf(rect, clientX, clientY) {
  if (!rect || !rect.width || !rect.height) return null
  const xPct = (clientX - rect.left) / rect.width
  const yPct = (clientY - rect.top) / rect.height
  if (xPct < 0 || xPct > 1 || yPct < 0 || yPct > 1) return null
  if (xPct < 0.25) return "left"
  if (xPct > 0.75) return "right"
  if (yPct < 0.25) return "top"
  if (yPct > 0.75) return "bottom"
  return "center"
}
