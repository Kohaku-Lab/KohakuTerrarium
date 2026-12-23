/** The text on either side of ``{param}``, for a value drawn in an element of its own. */
export function around(t, key, param = "name") {
  const [before, after = ""] = t(key, { [param]: "\0" }).split("\0")
  return { before, after }
}
