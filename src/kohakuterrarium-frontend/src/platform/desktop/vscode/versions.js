/**
 * Inside VS Code the page comes with the extension and may be older or newer than the
 * KT it shows. It says which of the two to update once a part is missing, or at once
 * when their main versions differ.
 */

import { computed, ref } from "vue"

import { editorVersions, inEditor, onEditor } from "@/platform/desktop/vscode/editor"

const missing = ref(null)
const dismissed = ref("")

const numbers = (version) => (/^\d+(\.\d+)*/.exec(version)?.[0] || "0").split(".").map(Number)

/** What to update, "kt" or "extension", so that a page made for `made` fits the version `kt`. */
export function olderOf(kt, made) {
  const [theirs, ours] = [numbers(kt), numbers(made)]
  for (let i = 0; i < Math.max(theirs.length, ours.length); i++) {
    const by = (theirs[i] || 0) - (ours[i] || 0)
    if (by) return by < 0 ? "kt" : "extension"
  }
  return "kt"
}

const keyOf = ({ version, update }) => `${version} ${update}`

/** `{version, update}` for the line to show, or null. */
export const versionNotice = computed(() =>
  missing.value && keyOf(missing.value) !== dismissed.value ? missing.value : null,
)

function note(version) {
  const { made } = editorVersions()
  missing.value = { version, update: olderOf(version, made) }
}

export function dismissVersions() {
  dismissed.value = missing.value ? keyOf(missing.value) : ""
}

/** Start watching; returns the function that stops. */
export function watchVersions() {
  if (!inEditor()) return () => {}
  const compare = () => {
    const { kt, made } = editorVersions()
    missing.value = null
    if (numbers(kt)[0] !== numbers(made)[0]) note(kt)
  }
  const onUnknown = ({ detail }) => note(detail.version)
  compare()
  window.addEventListener("kt:unknown-route", onUnknown)
  const stop = onEditor("server", compare)
  return () => {
    stop()
    window.removeEventListener("kt:unknown-route", onUnknown)
    missing.value = null
  }
}
