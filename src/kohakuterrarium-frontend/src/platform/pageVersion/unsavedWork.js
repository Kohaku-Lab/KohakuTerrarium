/**
 * What a reload of the page would lose.
 *
 * A place with work of its own registers a test under a kind; text typed into
 * any other field counts as the kind `form` until it was sent to the server,
 * is kept as a draft, or its field is gone. Search fields do not count.
 */

import { getCurrentScope, onScopeDispose } from "vue"

import { reloadPage } from "@/platform/pageVersion/reloadPage"

/** The kinds, in the order they are named to the user. */
export const UNSAVED_KINDS = ["attachments", "messageEdit", "files", "studio", "drives", "form"]

const DRAFT_PREFIX = "kt.chat.draft."
// These editors have a kind of their own; a terminal's input is no text of the page, and
// what is typed below `data-kept-typing` is kept on this device.
const NOT_FORMS = ".monaco-editor, .vditor, .xterm, .message-edit-form, [data-kept-typing]"
const SEARCH_WORDS = /search|filter|find|搜|查找|尋找|篩|筛|検索|絞り|フィルタ|검색|필터|suchen?\b/i
const TEXT_TYPES = new Set(["text", "email", "url", "tel", "password", "number"])

const tests = new Set()
const typed = new Map()

/** Register `test`, which says whether work of `kind` would be lost; ends with the caller's scope. */
export function registerUnsaved(kind, test) {
  const entry = { kind, test }
  tests.add(entry)
  const stop = () => tests.delete(entry)
  if (getCurrentScope()) onScopeDispose(stop)
  return stop
}

function isForm(field) {
  if (!field?.matches?.("input, textarea") || field.closest(NOT_FORMS)) return false
  if (field.tagName === "INPUT" && !TEXT_TYPES.has(field.type)) return false
  if (field.getAttribute("role") === "searchbox") return false
  return !SEARCH_WORDS.test(`${field.placeholder} ${field.getAttribute("aria-label") || ""}`)
}

/** Whether a field is on the page, or in a view that `KeepAlive` holds in its bare `div`. */
function stillThere(field) {
  if (field.isConnected) return true
  const root = field.getRootNode()
  return root.nodeName === "DIV" && !root.attributes.length
}

function isDraft(text) {
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i)
    if (key.startsWith(DRAFT_PREFIX) && localStorage.getItem(key) === text) return true
  }
  return false
}

function formOpen() {
  for (const [field, before] of typed) {
    if (!stillThere(field)) typed.delete(field)
    else if (field.value.trim() && field.value !== before && !isDraft(field.value)) return true
  }
  return false
}

function onFocus({ target }) {
  for (const field of typed.keys()) if (!stillThere(field)) typed.delete(field)
  if (isForm(target) && !typed.has(target)) typed.set(target, target.value)
}

function* leaves(value) {
  if (value && typeof value === "object")
    for (const item of Object.values(value)) yield* leaves(item)
  else yield String(value).trim()
}

/** Response interceptor: the text of a field that a successful request carried is saved. */
export function noteSaved(response) {
  const { method, data } = response?.config || {}
  if (!typed.size || typeof data !== "string" || /^get$/i.test(method || "get")) return response
  let body
  try {
    body = JSON.parse(data)
  } catch {
    body = data
  }
  const sent = new Set(leaves(body))
  for (const field of typed.keys()) if (sent.has(field.value.trim())) typed.set(field, field.value)
  return response
}

/** The kinds of work a reload would lose now. */
export function unsavedKinds() {
  const found = new Set([...tests].filter(({ test }) => test()).map(({ kind }) => kind))
  if (formOpen()) found.add("form")
  return UNSAVED_KINDS.filter((kind) => found.has(kind))
}

/** Start following what is typed; returns the function that stops. */
export function watchTyping() {
  document.addEventListener("focusin", onFocus)
  return () => {
    document.removeEventListener("focusin", onFocus)
    typed.clear()
  }
}

/** Reload, or `leave` the page another way, although work is lost, without the browser asking again. */
export function reloadAnyway(leave = reloadPage) {
  window.addEventListener("beforeunload", (event) => event.stopImmediatePropagation(), true)
  return leave()
}
