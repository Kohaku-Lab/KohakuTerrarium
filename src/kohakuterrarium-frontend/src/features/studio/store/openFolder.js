/** The folder open in this page. Each request names it: another window may have another one open. */

let folder = () => null

/** `get` answers with the path of the open folder, or null. */
export function nameFolder(get) {
  folder = get
}

export function folderHeader() {
  const path = folder()
  return path ? { "X-KT-Folder": encodeURIComponent(path) } : {}
}
