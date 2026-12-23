/**
 * The page inside VS Code. The extension runs `extensions/vscode/src/bridge` before the
 * page, which leaves `window.ktEditor`; everywhere else these do nothing.
 */

const bridge = () => (typeof window === "undefined" ? null : window.ktEditor) || null

/** Whether this page is shown inside VS Code. */
export const inEditor = () => bridge() !== null

/** Tell the extension something: its kind and the fields that go with it. */
export function tellEditor(kind, fields = {}) {
  bridge()?.tell(kind, fields)
}

/** Ask the extension and wait for its answer. */
export function askEditor(kind, fields = {}) {
  return bridge()?.ask(kind, fields) ?? Promise.reject(new Error("not inside VS Code"))
}

/** Call `listener` for what the extension says of a kind; returns the function that stops it. */
export const onEditor = (kind, listener) => bridge()?.on(kind, listener) ?? (() => {})

/** Whether VS Code is dark, as `matchMedia` tells it of the system: `{matches, addEventListener}`. */
export function watchEditorTheme() {
  const { body } = document
  const isDark = () => /\bvscode-(dark|high-contrast)(?!-light)\b/.test(body.className)
  return {
    get matches() {
      return isDark()
    },
    addEventListener(_change, listener) {
      let was = isDark()
      new MutationObserver(() => {
        if (was === isDark()) return
        was = isDark()
        listener()
      }).observe(body, { attributes: true, attributeFilter: ["class"] })
    },
  }
}

/** The language VS Code speaks, or "". */
export const editorLanguage = () => bridge()?.language ?? ""

/** `{kt, made}`: the version of the KT shown and the one this page belongs to. */
export const editorVersions = () => bridge()?.versions ?? null

/** The address of the KT that is shown; the page's own one is VS Code's. */
export const editorServer = () => bridge()?.server ?? ""

/** Whether that KT runs on the computer whose files VS Code shows. */
export const editorHere = () => bridge()?.here !== false

/** "runs" or "gone" when that KT is the one of the desktop app, else "". */
export const editorApp = () => bridge()?.app ?? ""

/** The folder open in VS Code, or "". */
export const editorFolder = () => bridge()?.folder ?? ""
