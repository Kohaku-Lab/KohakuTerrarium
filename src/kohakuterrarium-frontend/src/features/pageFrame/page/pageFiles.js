/** What the page of a file has KT do with the files beside it, and what it says of those that did not load. */

import { fileErrorText } from "@/platform/api/workspaceFiles"
import { useI18n } from "@/platform/i18n/i18n"
import { downloadUrl } from "@/platform/links/download"

const REFUSED = {
  outside: "app.fileOutside",
  framed: "app.fileFramed",
  unplayable: "app.fileUnplayable",
}
const URL_LIFETIME_MS = 60_000

/**
 * `folder()` is that of the page or null; `showFailure({message, line, file})` puts a line
 * above it, whose words are `why(file)`; `openFile({path, hash})` shows another file of the
 * folder, `comeBack()` the page again when its frame has left it for that file, and `renew()`
 * opens it anew when the server does not know its folder any more.
 */
export function usePageFiles(folder, { showFailure, openFile, comeBack, renew }) {
  const { t } = useI18n()
  // Pictures that came from elsewhere, though they are not in the folder.
  let shown = new Set()

  /** The name below the folder that `path` stands for in the page; "" when it is elsewhere. */
  function nameOf(path) {
    const { base, own } = folder()
    try {
      const { href } = new URL(path, base + own.split("/").map(encodeURIComponent).join("/"))
      return href.startsWith(base) ? decodeURIComponent(href.slice(base.length)) : ""
    } catch {
      return ""
    }
  }

  const tell = (name, code) =>
    showFailure({ message: `${name} ${code}`, line: 0, file: { name, code } })

  async function missed() {
    const now = folder()
    const all = await now.missed()
    if (folder() !== now) return []
    if (!all) renew()
    const names = (all || []).filter(({ name }) => !shown.has(name))
    names.forEach(({ name, code }) => tell(name, code))
    return names
  }

  async function refused({ name, why }) {
    if (!(why in REFUSED) || typeof name !== "string") return
    // What is not there does not play either.
    const now = folder()
    const gone = why === "unplayable" ? await missed().catch(() => []) : []
    if (folder() !== now) return
    if (!gone.some((one) => one.name.split("/").pop() === name)) tell(name.slice(0, 200), why)
  }

  function save({ name, blob, path }) {
    const called = String(
      name ||
        String(path || "")
          .split("/")
          .pop() ||
        "file",
    )
    if (typeof path === "string")
      return downloadUrl(folder().base + path.split("/").map(encodeURIComponent).join("/"), called)
    if (!(blob instanceof Blob)) return
    // Its type is left out: the address is one of KT itself.
    const url = URL.createObjectURL(new Blob([blob], { type: "application/octet-stream" }))
    downloadUrl(url, called)
    setTimeout(() => URL.revokeObjectURL(url), URL_LIFETIME_MS)
  }

  function heard(what, params) {
    if (!folder()) return
    if (what === "filesAsked") missed().catch(() => {})
    else if (what === "fileRefused") void refused(params)
    else if (what === "save") save(params)
    else if (what === "openFile" && typeof params.path === "string") {
      if (params.left) comeBack()
      openFile({ path: params.path, hash: String(params.hash || "") })
    }
  }

  return {
    heard,
    isShown: (path) => folder() && shown.add(nameOf(path)),
    isBeside: (path) => Boolean(folder() && nameOf(path)),
    forget: () => (shown = new Set()),
    why: ({ name, code }) =>
      REFUSED[code]
        ? t(REFUSED[code], { name })
        : `${name}: ${fileErrorText({ code, message: code }, t)}`,
  }
}
