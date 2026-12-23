/** Paths of the file tree as the server writes them, with either separator. */

const separatorOf = (path) => (path.includes("\\") ? "\\" : "/")

/** `name` inside `folder`. */
export function joinPath(folder, name) {
  const separator = separatorOf(folder)
  return folder.endsWith(separator) ? folder + name : folder + separator + name
}

/** The folder that holds `path`. */
export function folderOf(path) {
  const cut = path.lastIndexOf(separatorOf(path))
  const folder = path.slice(0, cut)
  return !folder || folder.endsWith(":") ? path.slice(0, cut + 1) : folder
}

/** Whether `path` is `top` or lies below it. */
export function isAtOrBelow(path, top) {
  return path === top || path.startsWith(joinPath(top, ""))
}

/** Whether `name` can name one file or folder. */
export function isFileName(name) {
  const text = String(name || "").trim()
  return !!text && text !== "." && text !== ".." && !/[\\/]/.test(text)
}
