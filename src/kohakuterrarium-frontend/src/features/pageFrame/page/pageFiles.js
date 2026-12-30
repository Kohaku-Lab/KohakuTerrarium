/** What the page of a file has KT do with the files beside it, and what it says of those that did not load. */

import { filesElsewhere } from "@/features/pageFrame/page/namedFiles"
import { onDisk } from "@/features/pageFrame/page/onDisk"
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
  // What the page loads though it lies outside the folder: the names below it, by whole path.
  let elsewhere = {}

  /** Let the page `html` load the files elsewhere that it names itself. */
  function reach(html) {
    elsewhere = {}
    return reachMore(html)
  }

  /** The same for a part of the page, beside those before it; gives the names that are new. */
  async function reachMore(html) {
    const now = folder()
    if (!now?.root) return {}
    const all = filesElsewhere(html, onDisk(globalThis, now))
    const paths = all.filter((path) => !(path in elsewhere))
    if (!paths.length) return {}
    const names = await now.reach(paths)
    const more = Object.fromEntries(
      paths.map((path, i) => [path, names[i]]).filter((one) => one[1]),
    )
    elsewhere = { ...elsewhere, ...more }
    return more
  }
  const wholeOf = (name) => Object.keys(elsewhere).find((path) => elsewhere[path] === name)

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
    const names = (all || [])
      .filter(({ name }) => !shown.has(name))
      .map(({ name, code }) => ({ name: wholeOf(name) || name, code }))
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
      const hash = String(params.hash || "")
      const whole = wholeOf(params.path)
      openFile(whole ? { path: whole, hash, elsewhere: true } : { path: params.path, hash })
    }
  }

  return {
    heard,
    reach,
    reachMore,
    /** What `onDisk` and the page's own script need of the folder. */
    inFrame: () => {
      const { base, own, root = "", hash = "" } = folder()
      return { base, own, hash, root, elsewhere }
    },
    isShown: (path) => folder() && shown.add(nameOf(path)),
    isBeside: (path) => Boolean(folder() && nameOf(path)),
    forget: () => (shown = new Set()),
    why: ({ name, code }) =>
      REFUSED[code]
        ? t(REFUSED[code], { name })
        : `${name}: ${fileErrorText({ code, message: code }, t)}`,
  }
}
