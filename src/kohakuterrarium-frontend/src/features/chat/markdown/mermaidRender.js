/**
 * Mermaid diagrams for chat: loaded on first use, rendered with
 * ``securityLevel: "strict"`` in the page's light or dark theme, and cached
 * by theme and source so a re-rendered message reuses its SVG.
 *
 * Host-neutral: callers pass the page's ``Document`` (``pageTheme``,
 * ``renderMermaid``) instead of this module reading a global.
 */

import { mermaidTheme } from "../message/mermaidTheme.js"

const MAX_CACHE = 100

let loading = null
let seq = 0
const svgs = new Map()
const failures = new Map()

/** ``"dark"`` or ``"default"``: the Mermaid theme matching ``doc``'s color mode. */
export function pageTheme(doc) {
  return doc?.documentElement?.classList.contains("dark") ? "dark" : "default"
}

const themeWatchers = new Set()
let themeObserver = null

// Made apart from its first watcher, which it would keep.
function observeTheme(doc) {
  let shown = pageTheme(doc)
  const observer = new MutationObserver(() => {
    if (pageTheme(doc) === shown) return
    shown = pageTheme(doc)
    for (const watcher of [...themeWatchers]) watcher()
  })
  observer.observe(doc.documentElement, { attributeFilter: ["class"] })
  return observer
}

/** Call ``fn`` whenever ``doc`` changes between light and dark; returns the way to stop. */
export function watchPageTheme(doc, fn) {
  if (!doc?.documentElement || typeof MutationObserver === "undefined") return () => {}
  themeObserver ??= observeTheme(doc)
  themeWatchers.add(fn)
  return () => {
    themeWatchers.delete(fn)
    if (themeWatchers.size) return
    themeObserver?.disconnect()
    themeObserver = null
  }
}

function keyOf(source, theme) {
  return `${theme}\n${source}`
}

function remember(map, key, value) {
  map.delete(key)
  map.set(key, value)
  if (map.size > MAX_CACHE) map.delete(map.keys().next().value)
}

function loadMermaid() {
  loading ??= import("mermaid").then((mod) => mod.default || mod)
  return loading
}

/** The cached SVG for ``source`` in ``theme``, or null. */
export function cachedMermaid(source, theme = "default") {
  return svgs.get(keyOf(source, theme)) ?? null
}

/** The cached render error for ``source`` in ``theme``, or null. */
export function mermaidFailure(source, theme = "default") {
  return failures.get(keyOf(source, theme)) ?? null
}

/** Render ``source`` to an SVG string in ``doc``'s theme; rejects with the Mermaid error. */
export async function renderMermaid(source, doc = null) {
  const theme = pageTheme(doc)
  const key = keyOf(source, theme)
  if (svgs.has(key)) return svgs.get(key)
  if (failures.has(key)) throw new Error(failures.get(key))
  const mermaid = await loadMermaid()
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    theme: "base",
    themeVariables: mermaidTheme(theme === "dark"),
    flowchart: { wrappingWidth: 220 },
    // Keep HTML labels under the same wrapping rules during measurement and display.
    themeCSS: "foreignObject { overflow-wrap: normal; word-break: normal; }",
  })
  const id = `kt-mermaid-${++seq}`
  try {
    const { svg } = await mermaid.render(id, source)
    remember(svgs, key, svg)
    return svg
  } catch (err) {
    doc?.getElementById(`d${id}`)?.remove()
    doc?.getElementById(id)?.remove()
    const message = err?.message || String(err)
    remember(failures, key, message)
    throw new Error(message)
  }
}

/** The words in a diagram, each once, for who does not see it. */
function wordsIn(el) {
  const texts = [...el.querySelectorAll(".nodeLabel, .edgeLabel, text")].map((one) =>
    one.textContent.trim().replace(/\s+/g, " "),
  )
  return [...new Set(texts)].filter(Boolean).join(", ").slice(0, 400)
}

/** Makes a drawn diagram what opens large by a click or a key; `name` says what kind of thing it is. */
function makeButton(el, name) {
  el.setAttribute("role", "button")
  el.setAttribute("tabindex", "0")
  el.setAttribute("aria-label", [name, wordsIn(el)].filter(Boolean).join(": "))
}

function place(el, svg, name) {
  el.innerHTML = svg
  el.setAttribute("data-state", "done")
  makeButton(el, name)
}

function drawInto(el, name) {
  if (el.hasAttribute("data-state")) return
  el.setAttribute("data-state", "loading")
  renderMermaid(el.getAttribute("data-source") || "", el.ownerDocument)
    .then((svg) => {
      if (!el.isConnected) return
      place(el, svg, name)
    })
    .catch(() => {
      if (el.isConnected) el.setAttribute("data-state", "error")
    })
}

/** Far above and below the view a diagram of a conversation stays as its source. */
const NEAR = "800px 0px"
const names = new WeakMap()
let nearing = null

/** Draw the diagram of `el` once a reader is near it, which takes a phone a tenth of a second each. */
function drawWhenNear(el, name) {
  names.set(el, name)
  nearing ??= new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries) {
        if (!isIntersecting && target.isConnected) continue
        nearing.unobserve(target)
        if (isIntersecting) drawInto(target, names.get(target))
      }
    },
    { rootMargin: NEAR, scrollMargin: NEAR },
  )
  nearing.observe(el)
}

/** The rows of a conversation; anything else, such as a document that is printed, is drawn whole. */
const inConversation = (el) =>
  typeof IntersectionObserver !== "undefined" &&
  el.ownerDocument === document &&
  el.closest("[data-message-key]")

/**
 * Fill every ``.kt-mermaid`` placeholder under ``root`` that has no diagram yet, in a
 * conversation when it comes near the view; `name` is the word for one.
 */
export function hydrateMermaid(root, name = "") {
  if (!root?.querySelectorAll) return
  const doc = root.ownerDocument || null
  const theme = pageTheme(doc)
  for (const el of root.querySelectorAll('.kt-mermaid[data-state="done"]:not([role])'))
    makeButton(el, name)
  for (const el of root.querySelectorAll(".kt-mermaid:not([data-state])")) {
    const source = el.getAttribute("data-source") || ""
    const cached = cachedMermaid(source, theme)
    if (cached) {
      place(el, cached, name)
      continue
    }
    if (inConversation(el)) drawWhenNear(el, name)
    else drawInto(el, name)
  }
}

/** Draw every diagram under ``root`` again in the page's theme; the old one stays until then. */
export function redrawMermaid(root, name) {
  if (!root?.querySelectorAll) return
  for (const el of root.querySelectorAll(".kt-mermaid[data-state]")) {
    el.removeAttribute("data-state")
  }
  hydrateMermaid(root, name)
}
