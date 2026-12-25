/** The files a kt.ui component may name, and the reader its host gives it. */

import { provide } from "vue"

/** Under what the blocks find the reader of their host. */
export const UI_FILES_KEY = Symbol("kt-ui-files")

const DRIVE = /^[a-z]:[\\/]/i
const SCHEME = /^[a-z][a-z\d+.-]*:/i
const ARTIFACT = /^\/api\/sessions\/[^/]+\/artifacts\/./

/** Install `{image(path, {signal}) -> url, release(url), text(path, {signal}) -> string, errorText(error)}` for the blocks below. */
export function provideUiFiles(files) {
  provide(UI_FILES_KEY, files)
}

/** Whether ``src`` is a file path: no URL, no network share, no other server route. */
export function isFilePath(src) {
  if (typeof src !== "string" || !src.trim() || /[\0-\x1f]/.test(src)) return false
  const path = src.trim()
  if (/^[\\/]{2}/.test(path)) return false
  if (SCHEME.test(path) && !DRIVE.test(path)) return false
  return !/^\/api(?:\/|$)/i.test(path) || ARTIFACT.test(path)
}

/** A path as a person reads it: a session artifact by its file name, never by its storage address. */
export function readablePath(path) {
  const text = String(path ?? "")
  return ARTIFACT.test(text) ? text.replace(/^\/api\/sessions\/[^/]+\/artifacts\//, "") : text
}
