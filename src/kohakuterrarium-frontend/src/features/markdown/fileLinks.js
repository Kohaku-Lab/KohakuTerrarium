/**
 * Clickable file paths in chat text. A host that can show workspace files
 * provides an opener; ``MarkdownRenderer`` and the tool-call headers then turn
 * the paths they show into links that call it. Hosts that provide nothing keep
 * plain text, and nothing is ever read before a click.
 */

import { inject, provide } from "vue"

import { findLocalPaths, isCjkFileName, parseLocalPath } from "./localPaths.js"

const FILE_LINKS_KEY = Symbol("kt-file-links")

/** ``open({path, line, endLine})`` is called when the user opens a path. */
export function provideFileLinks(open) {
  provide(FILE_LINKS_KEY, typeof open === "function" ? open : null)
}

export function useFileLinks() {
  return inject(FILE_LINKS_KEY, null)
}

/** The target a rendered file link points at, or null for any other element. */
export function fileLinkTarget(element) {
  const link = element?.closest?.(".kt-file-link[data-file-path]")
  if (!link) return null
  const { filePath, fileLine, fileEndLine } = link.dataset
  return {
    path: filePath,
    line: Number(fileLine) || null,
    endLine: Number(fileEndLine) || null,
  }
}

function fileLinkAttrs(target) {
  const attrs = [
    ["class", "kt-file-link"],
    ["role", "link"],
    ["tabindex", "0"],
    ["title", target.path + (target.line ? `:${target.line}` : "")],
    ["data-file-path", target.path],
  ]
  if (target.line) attrs.push(["data-file-line", String(target.line)])
  if (target.endLine) attrs.push(["data-file-end-line", String(target.endLine)])
  return attrs
}

// file:///C:/a.md names C:/a.md, file:///home/a.md names /home/a.md.
const FILE_ADDRESS = /^file:\/\/(?:localhost)?\/(?=([a-z]:|[a-z]%3A)?)/i

/** The local file a Markdown link target names (`docs/a%20b.md#L3`, `file:///C:/a.md`), or null. */
export function linkTargetPath(href) {
  if (!href || href.startsWith("#") || href.includes("?")) return null
  let text = href.replace(FILE_ADDRESS, (_, drive) => (drive ? "" : "/"))
  try {
    text = decodeURIComponent(text)
  } catch {
    // A stray "%" stays literal.
  }
  const hash = text.indexOf("#")
  if (hash > 0 && !/^#L\d+(?:-L?\d+)?$/.test(text.slice(hash))) text = text.slice(0, hash)
  return parseLocalPath(text, "link")
}

// Emphasis written with underscores can be part of a name: src/__init__.py.
const isUnderscoreMark = (token) =>
  /^(?:em|strong)_(?:open|close)$/.test(token.type) && token.markup.startsWith("_")
const isRunToken = (token) =>
  token.type === "text" || token.type === "text_special" || isUnderscoreMark(token)
const rawOf = (token) => {
  if (token.type === "text_special") return token.markup || token.content
  return token.type === "text" ? token.content : token.markup
}

/** Keep a file with a CJK name (`清單.md`) from becoming a link to a web address. */
export function applyFileNameRule(md) {
  const match = md.linkify.match.bind(md.linkify)
  md.linkify.match = (text) =>
    match(text)?.filter(({ schema, raw }) => schema || !isCjkFileName(raw)) || []
  return md
}

/** Teach a markdown-it instance to render file paths as links for `fileLinkTarget`. */
export function applyFileLinkRule(md) {
  const isAllowed = md.validateLink
  md.validateLink = (href) =>
    isAllowed(href) || (/^file:/i.test(href) && linkTargetPath(href) !== null)
  md.core.ruler.before("linkify", "kt_file_links", (state) => {
    for (const block of state.tokens) {
      if (block.type === "inline" && block.children)
        block.children = linkInline(state, block.children)
    }
  })
  return md
}

function wrap(state, target, children, level) {
  const open = new state.Token("link_open", "a", 1)
  open.attrs = fileLinkAttrs(target)
  open.level = level
  const close = new state.Token("link_close", "a", -1)
  close.level = level
  return [open, ...children, close]
}

function textToken(state, content, level) {
  const token = new state.Token("text", "", 0)
  token.content = content
  token.level = level
  return token
}

function linkInline(state, tokens) {
  const out = []
  let run = []
  let linkDepth = 0
  const flush = () => {
    if (run.length) out.push(...linkRun(state, run))
    run = []
  }
  for (const token of tokens) {
    if (!linkDepth && isRunToken(token)) {
      run.push(token)
      continue
    }
    flush()
    if (token.type === "link_open") {
      linkDepth++
      const target = token.info === "auto" ? null : linkTargetPath(token.attrGet("href"))
      if (target) token.attrs = fileLinkAttrs(target)
    } else if (token.type === "link_close") linkDepth--
    else if (token.type === "code_inline" && !linkDepth) {
      const target = parseLocalPath(token.content.replace(/^(["'])(.+)\1$/, "$2"), "code")
      if (target) {
        out.push(...wrap(state, target, [token], token.level))
        continue
      }
    }
    out.push(token)
  }
  flush()
  return out
}

/** Link the paths in one unbroken stretch of text tokens. */
function linkRun(state, tokens) {
  const starts = []
  let raw = ""
  for (const token of tokens) {
    starts.push(raw.length)
    raw += rawOf(token)
  }
  const found = findLocalPaths(raw)
  if (!found.length) return tokens
  const out = []
  let index = 0
  let offset = 0
  // Copies tokens up to raw position `to`; only plain text can be cut in the middle.
  const copyUntil = (to) => {
    while (index < tokens.length) {
      const token = tokens[index]
      const end = starts[index] + rawOf(token).length
      if (end > to) break
      if (offset && token.content.length > offset)
        out.push(textToken(state, token.content.slice(offset), token.level))
      else if (!offset) out.push(token)
      index++
      offset = 0
    }
    if (index < tokens.length && starts[index] < to) {
      const token = tokens[index]
      const cut = to - starts[index]
      if (cut > offset) out.push(textToken(state, token.content.slice(offset, cut), token.level))
      offset = cut
    }
  }
  for (const target of found) {
    if (!cutsCleanly(tokens, starts, target)) continue
    copyUntil(target.start)
    const level = tokens[index].level
    out.push(
      ...wrap(state, target, [textToken(state, raw.slice(target.start, target.end), level)], level),
    )
    while (index < tokens.length && starts[index] + rawOf(tokens[index]).length <= target.end)
      index++
    offset = index < tokens.length ? Math.max(0, target.end - starts[index]) : 0
  }
  copyUntil(raw.length)
  return out
}

/** Whether a path starts and ends inside plain text and holds only whole emphasis pairs. */
function cutsCleanly(tokens, starts, { start, end }) {
  let depth = 0
  for (const [i, token] of tokens.entries()) {
    const from = starts[i]
    const to = from + rawOf(token).length
    if (to <= start || from >= end) continue
    if (token.type !== "text" && (from < start || to > end)) return false
    if (isUnderscoreMark(token)) {
      depth += token.nesting
      if (depth < 0) return false
    }
  }
  return depth === 0
}
