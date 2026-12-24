/**
 * The markdown-it instances that turn chat text into HTML. Making one costs more
 * than rendering a short message, so messages that need the same one share it.
 */

import MarkdownIt from "markdown-it"
import markdownItKatex from "@vscode/markdown-it-katex"
import markdownItCjkFriendly from "markdown-it-cjk-friendly"

import { applyExternalLinkRule } from "../../../platform/links/externalLinks.js"
import { highlightCode } from "./codeHighlight.js"
import { applyFileLinkRule, applyFileNameRule } from "./fileLinks.js"
import { applyLongCellRule } from "./longCells.js"
import { applyMentionRule } from "./mentions.js"
import { cachedMermaid, mermaidFailure, pageTheme } from "./mermaidRender.js"
import { applyStickerRule } from "./stickers.js"
import { applySymbolRule } from "./symbols.js"
import { applyTaskListRule } from "./taskList.js"

const katexPlugin =
  typeof markdownItKatex === "function" ? markdownItKatex : markdownItKatex?.default

// The kinds of text of one conversation; the one used longest ago goes first.
const KEPT = 8
// Kept by what the conversation provides, so they go when it is closed.
const ofConversation = new WeakMap()
const ofNone = []

function enginesFor({ openFile, mentions, symbols, stickers }) {
  const host = openFile || mentions || symbols || stickers
  if (!host) return ofNone
  if (!ofConversation.has(host)) ofConversation.set(host, [])
  return ofConversation.get(host)
}

/**
 * The instance for texts with these properties: `breaks` keeps single newlines,
 * `pinnable` gives code blocks "Open in canvas", `origin` is the server that links
 * belong to, `openFile`, `mentions`, `symbols` and `stickers` are what the host provides (or
 * null), `label(key)` gives the words on a code block.
 */
export function markdownEngine(wants) {
  const engines = enginesFor(wants)
  const at = engines.findIndex((one) => Object.keys(wants).every((k) => one.wants[k] === wants[k]))
  const [found] = at < 0 ? [{ wants, md: create(wants) }] : engines.splice(at, 1)
  engines.push(found)
  if (engines.length > KEPT) engines.shift()
  return found.md
}

// Keep this scan in lockstep with markdown-it 14.3's rules_block/fence.mjs.
// It deliberately uses StateBlock's container-relative offsets and indentation;
// raw source regexes cannot distinguish real closers inside nested containers.
function fenceHasEndMarker(state, startLine, endLine) {
  let pos = state.bMarks[startLine] + state.tShift[startLine]
  let max = state.eMarks[startLine]

  if (state.sCount[startLine] - state.blkIndent >= 4 || pos + 3 > max) return false

  const marker = state.src.charCodeAt(pos)
  if (marker !== 0x7e && marker !== 0x60) return false

  const markerStart = pos
  pos = state.skipChars(pos, marker)
  const markerLength = pos - markerStart
  if (markerLength < 3) return false

  const params = state.src.slice(pos, max)
  if (marker === 0x60 && params.indexOf(String.fromCharCode(marker)) >= 0) return false

  let nextLine = startLine
  for (;;) {
    nextLine++
    if (nextLine >= endLine) return false

    pos = state.bMarks[nextLine] + state.tShift[nextLine]
    const lineStart = pos
    max = state.eMarks[nextLine]

    if (pos < max && state.sCount[nextLine] < state.blkIndent) return false
    if (state.src.charCodeAt(pos) !== marker) continue
    if (state.sCount[nextLine] - state.blkIndent >= 4) continue

    pos = state.skipChars(pos, marker)
    if (pos - lineStart < markerLength) continue

    pos = state.skipSpaces(pos)
    if (pos < max) continue

    return true
  }
}

function create({ breaks, pinnable, origin, openFile, mentions, symbols, stickers, label }) {
  const md = new MarkdownIt({
    html: false,
    linkify: true,
    typographer: false,
    breaks,
    highlight(str, lang) {
      try {
        return highlightCode(str, lang) ?? md.utils.escapeHtml(str)
      } catch {
        return md.utils.escapeHtml(str)
      }
    },
  })

  const codeBlockHtml = (lang, fenceHtml) => {
    const displayLang = md.utils.escapeHtml(lang || "text")
    const styledFenceHtml = fenceHtml.replace("<pre>", '<pre class="hljs">')
    const copy = md.utils.escapeHtml(label("chat.copy"))
    const pin = md.utils.escapeHtml(label("chat.openInCanvas"))
    return (
      `<div class="code-block">` +
      `<div class="code-header">` +
      `<span class="code-lang">${displayLang}</span>` +
      (pinnable ? `<button class="code-pin-btn" title="${pin}">${pin}</button>` : "") +
      `<button class="code-copy-btn" title="${copy}">${copy}</button>` +
      `</div>` +
      styledFenceHtml +
      `</div>`
    )
  }

  const fenceBlockRule = md.block.ruler.__rules__.find((rule) => rule.name === "fence")
  if (!fenceBlockRule) throw new Error("markdown-it fence block rule not found")
  const originalFenceBlock = fenceBlockRule.fn
  const fenceBlockAlt = [...fenceBlockRule.alt]
  md.block.ruler.at(
    "fence",
    (state, startLine, endLine, silent) => {
      const closed = !silent && fenceHasEndMarker(state, startLine, endLine)
      const tokenCount = state.tokens.length
      const matched = originalFenceBlock(state, startLine, endLine, silent)
      if (matched && !silent) {
        const token = state.tokens[tokenCount]
        token.meta = { ...token.meta, unclosedFence: !closed }
      }
      return matched
    },
    { alt: fenceBlockAlt },
  )

  const originalFenceRule = md.renderer.rules.fence
  md.renderer.rules.fence = (tokens, idx, options, env, renderer) => {
    const token = tokens[idx]
    const lang =
      md.utils
        .unescapeAll(token.info || "")
        .trim()
        .split(/[ \t]+/, 1)[0] || ""
    if (lang === "mermaid" && !token.meta?.unclosedFence && token.content.trim()) {
      const source = token.content.replace(/\n$/, "")
      const theme = pageTheme(globalThis.document)
      const svg = cachedMermaid(source, theme)
      const attr = md.utils.escapeHtml(source)
      if (svg) return `<div class="kt-mermaid" data-state="done" data-source="${attr}">${svg}</div>`
      if (!mermaidFailure(source, theme)) {
        return `<div class="kt-mermaid" data-source="${attr}">${codeBlockHtml(lang, originalFenceRule(tokens, idx, options, env, renderer))}</div>`
      }
    }
    let fenceHtml
    if (token.meta?.unclosedFence) {
      fenceHtml = originalFenceRule(tokens, idx, { ...options, highlight: null }, env, renderer)
    } else {
      fenceHtml = originalFenceRule(tokens, idx, options, env, renderer)
    }
    return codeBlockHtml(lang, fenceHtml)
  }

  // CJK text puts punctuation right inside emphasis ("**重點：**正文"), which plain
  // CommonMark flanking rules leave unrendered.
  md.use(markdownItCjkFriendly)
  applyTaskListRule(md)
  applyLongCellRule(md)

  if (typeof katexPlugin === "function") {
    md.use(katexPlugin)
  }

  // Model-authored links must not navigate the shell away from the app.
  applyExternalLinkRule(md, origin)
  applyFileNameRule(md)
  if (openFile) applyFileLinkRule(md)
  if (mentions) applyMentionRule(md, mentions)
  if (symbols) applySymbolRule(md, symbols)
  if (stickers) applyStickerRule(md, stickers)
  return md
}
