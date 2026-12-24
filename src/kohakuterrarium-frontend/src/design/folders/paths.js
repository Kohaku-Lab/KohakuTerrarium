/** Paths as the machine writes them that has the folders. */

/** The last part of `path`; a drive or `/` is its own name. */
export function baseName(path) {
  const parts = String(path || "").split(/[\\/]/)
  return parts.filter(Boolean).at(-1) || path || ""
}

/** The folder `name` inside `path`. */
export function folderIn(path, name) {
  return `${path.replace(/[\\/]$/, "")}${path.includes("\\") ? "\\" : "/"}${name}`
}
