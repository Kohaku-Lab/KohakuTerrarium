/** Paths of files on any system: absolute, comparable, and as seen from a folder. */

const ABSOLUTE = /^(?:[\\/]|[A-Za-z]:[\\/])/

/** `path` as seen from the folder `base`: absolute, "/" between parts, no "." or "..". */
export function fullPath(base, path) {
  const joined = ABSOLUTE.test(path) || !base ? path : `${base.replace(/[\\/]+$/, "")}/${path}`
  const text = joined.replace(/\\/g, "/")
  const lead = /^\/{0,2}/.exec(text)[0]
  const parts = []
  for (const part of text.slice(lead.length).split("/")) {
    if (part === "..") parts.pop()
    else if (part && part !== ".") parts.push(part)
  }
  return lead + parts.join("/")
}

/** Equal for two spellings of one file; Windows paths compare without case. */
export function pathKey(path) {
  return /^(?:[A-Za-z]:|\/\/)/.test(path) ? path.toLowerCase() : path
}

/** `path` below the folder `base`, or `path` itself when it is elsewhere. */
export function pathBelow(base, path) {
  const root = base && `${fullPath("", base).replace(/\/$/, "")}/`
  return root && pathKey(path).startsWith(pathKey(root)) ? path.slice(root.length) : path
}
