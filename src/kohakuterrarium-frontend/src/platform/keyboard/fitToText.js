/**
 * A text field as tall as its text, up to its `max-height`. With `field-sizing: content` in its CSS
 * the browser does it; for one that cannot, the height is measured on a copy of the field. The field
 * itself is never made small for that: what stands above it would jump, and a conversation would
 * take the jump for its reader scrolling up.
 */

const LIKE = [
  "boxSizing",
  "direction",
  "fontFamily",
  "fontFeatureSettings",
  "fontSize",
  "fontStyle",
  "fontWeight",
  "letterSpacing",
  "lineHeight",
  "overflowWrap",
  "paddingBottom",
  "paddingLeft",
  "paddingRight",
  "paddingTop",
  "tabSize",
  "textIndent",
  "whiteSpace",
  "wordBreak",
  "wordSpacing",
]

const byItself = () => !!globalThis.CSS?.supports?.("field-sizing", "content")

function copyOf(field) {
  const copy = document.createElement("textarea")
  const style = getComputedStyle(field)
  for (const name of LIKE) copy.style[name] = style[name]
  Object.assign(copy.style, {
    position: "fixed",
    visibility: "hidden",
    border: "0",
    width: `${field.clientWidth}px`,
  })
  copy.rows = field.rows
  copy.placeholder = field.placeholder
  copy.value = field.value
  return copy
}

/** Makes `field` as tall as what it holds, where its browser does not do so. */
export function fitToText(field) {
  if (!field || byItself()) return
  const copy = copyOf(field)
  document.body.append(copy)
  field.style.height = `${copy.scrollHeight + field.offsetHeight - field.clientHeight}px`
  copy.remove()
}
