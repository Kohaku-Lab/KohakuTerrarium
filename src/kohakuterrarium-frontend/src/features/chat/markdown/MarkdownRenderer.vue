<template>
  <!-- eslint-disable-next-line vue/no-v-html -->
  <div ref="rootEl" class="md-content" @click="onClick" @keydown.enter="onEnter" v-html="rendered" />
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue"
import MarkdownIt from "markdown-it"
import markdownItKatex from "@vscode/markdown-it-katex"
import markdownItCjkFriendly from "markdown-it-cjk-friendly"

import { useChatLabels } from "../message/chatLabels.js"
import { copyText } from "../../../platform/clipboard/clipboard.js"
import { codeLanguages, highlightCode } from "./codeHighlight.js"
import { useCodePin } from "./codePin.js"
import { applyExternalLinkRule, resolvePlatformLink, shouldOpenThroughHost } from "../../../platform/links/externalLinks.js"
import { applyFileLinkRule, fileLinkTarget, useFileLinks } from "./fileLinks.js"
import { IncrementalMarkdownRenderer } from "./markdownIncremental.js"
import { createMarkdownMediaResolver, useMediaResolver } from "./mediaResolver.js"
import { applyMentionRule, mentionTarget, useMentions } from "./mentions.js"
import { cachedMermaid, hydrateMermaid, mermaidFailure, pageTheme, redrawMermaid, watchPageTheme } from "./mermaidRender.js"
import { applySymbolRule, useSymbols } from "./symbols.js"
import { applyTaskListRule } from "./taskList.js"
import { usePlatformLinkOpener } from "../../../platform/links/platformLink.js"
import "../message/code-theme.css"

const props = defineProps({
  content: { type: String, default: "" },
  origin: { type: String, default: null },
  // ``breaks: true`` matches the chat-app convention: a single newline
  // becomes a ``<br>`` instead of CommonMark's soft-break-as-space, so
  // user-typed messages preserve their line breaks. Off by default to
  // keep the assistant render strictly CommonMark.
  breaks: { type: Boolean, default: false },
  // ``false`` hides "Open in canvas" even when the host provides a pin handler.
  canPin: { type: Boolean, default: true },
})

const rootEl = ref(null)
const pinHandler = props.canPin ? useCodePin() : null
const openFile = useFileLinks()
const mentions = useMentions()
const symbols = useSymbols()
const label = useChatLabels()

// A host that owns a backend URL installs a platform link opener (see
// ``platformLink.js``); a Markdown link click is then handed to it instead of
// navigating the document. The Dashboard installs none, so links keep the
// browser's native behavior.
const platformLinkOpener = usePlatformLinkOpener()

// Artifact images inside markdown resolve through the same host-neutral media
// resolver the shared leaves use: the browser keeps the direct same-origin URL
// (a no-op swap), while the VS Code webview replaces the route with a
// Host-spooled URI. This is a post-render pass on the shared renderer, not an
// Extension-only DOM MutationObserver, so both hosts share one implementation.
const mediaImages = createMarkdownMediaResolver(useMediaResolver())
function syncMedia() {
  nextTick(() => {
    mediaImages.resolve(rootEl.value)
    hydrateMermaid(rootEl.value)
  })
}

function codeBlockHtml(lang, fenceHtml) {
  const displayLang = md.utils.escapeHtml(lang || "text")
  const styledFenceHtml = fenceHtml.replace("<pre>", '<pre class="hljs">')
  const copy = md.utils.escapeHtml(label("chat.copy"))
  const pin = md.utils.escapeHtml(label("chat.openInCanvas"))
  return `<div class="code-block">` + `<div class="code-header">` + `<span class="code-lang">${displayLang}</span>` + (pinHandler ? `<button class="code-pin-btn" title="${pin}">${pin}</button>` : "") + `<button class="code-copy-btn" title="${copy}">${copy}</button>` + `</div>` + styledFenceHtml + `</div>`
}

const md = new MarkdownIt({
  html: false,
  linkify: true,
  typographer: false,
  breaks: props.breaks,
  highlight(str, lang) {
    try {
      return highlightCode(str, lang) ?? md.utils.escapeHtml(str)
    } catch {
      return md.utils.escapeHtml(str)
    }
  },
})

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

const katexPlugin = typeof markdownItKatex === "function" ? markdownItKatex : markdownItKatex?.default
if (typeof katexPlugin === "function") {
  md.use(katexPlugin)
}

// Model-authored links must not navigate the shell away from the app.
applyExternalLinkRule(md, props.origin)
if (openFile) applyFileLinkRule(md)
if (mentions) applyMentionRule(md, mentions)
if (symbols) applySymbolRule(md, symbols)

function onEnter(e) {
  const file = openFile && fileLinkTarget(e.target)
  const name = mentions && mentionTarget(e.target)
  if (file) openFile(file)
  else if (name) mentions.open(name)
}

function onClick(e) {
  const file = openFile && fileLinkTarget(e.target)
  if (file) {
    e.preventDefault()
    openFile(file)
    return
  }
  const name = mentions && mentionTarget(e.target)
  if (name) {
    mentions.open(name)
    return
  }
  const pin = e.target.closest(".code-pin-btn")
  if (pin && pinHandler) {
    const block = pin.closest(".code-block")
    const content = block?.querySelector("pre code")?.textContent || ""
    const lang = block?.querySelector(".code-lang")?.textContent || "text"
    if (content) pinHandler({ content: content.replace(/\n$/, ""), lang })
    return
  }
  const btn = e.target.closest(".code-copy-btn")
  if (btn) {
    const code = btn.closest(".code-block")?.querySelector("pre code")
    const flash = (label, done) => {
      const orig = btn.textContent
      btn.textContent = label
      if (done) btn.classList.add("copied")
      setTimeout(() => {
        btn.textContent = orig
        btn.classList.remove("copied")
      }, 1500)
    }
    copyText(code?.textContent || "").then(
      () => flash(label("chat.copyDone"), true),
      () => flash("✕", false),
    )
    return
  }
  // Shared Markdown link guard. When the host installed a platform opener, a
  // relative/external link click is handed to it (resolved Host-side against the
  // backend URL) and the document never navigates; `#hash` and `mailto:`/`tel:`
  // keep their default handling. Without an opener, a relative link the host
  // cannot resolve locally (no explicit origin) is swallowed here so it never
  // destroys the app, while the browser host keeps its normal in-app navigation.
  // A backend file link (`/api/...`) is rendered `_blank`; a desktop shell's
  // document link guard has already claimed it when `defaultPrevented` is set.
  if (e.defaultPrevented) return
  const anchor = e.target.closest?.("a[href]")
  if (!anchor) return
  const href = anchor.getAttribute("href")
  if (typeof platformLinkOpener === "function" && shouldOpenThroughHost(href)) {
    e.preventDefault()
    platformLinkOpener(href)
    return
  }
  if (resolvePlatformLink(href, props.origin).unavailable) {
    e.preventDefault()
  }
}

/*
 * Invisible / formatting / combining characters that can silently split
 * KaTeX control sequences. Without stripping, `\int` with any of these
 * inserted between `\i` and `nt` tokenizes as `\i` (undefined) + text.
 * None of these are ever semantically meaningful in chat markdown, so
 * we strip globally rather than per-math-block.
 *
 * `\p{Cf}` covers the entire Unicode Format category (soft hyphen,
 * bidi controls, zero-width joiners, word joiner, BOM, deprecated
 * format chars, Arabic/Mongolian/Kaithi/Egyptian/Duployan/Musical
 * format chars, language tags, …). Explicit ranges cover a few
 * problematic codepoints outside Cf:
 * - U+0332             COMBINING LOW LINE (KaTeX's error-display underline)
 * - U+034F             COMBINING GRAPHEME JOINER
 * - U+115F, U+1160     HANGUL CHOSEONG / JUNGSEONG FILLER
 * - U+17B4, U+17B5     KHMER VOWEL INHERENT AQ / AA
 * - U+3164             HANGUL FILLER
 * - U+FE00-U+FE0F      Variation selectors (Mn, not Cf)
 */
const INVISIBLE_CHARS = /[\u0332\u034F\u115F\u1160\u17B4\u17B5\u3164\uFE00-\uFE0F]|\p{Cf}/gu

/*
 * Pre-process content to normalize LaTeX delimiters:
 * - \( ... \) -> $ ... $  (inline)
 * - \[ ... \] -> $$ ... $$ (block, on own lines)
 * - Ensure $$ blocks have blank lines around them
 * Also strips invisible characters that break KaTeX tokenization.
 */
function preprocessLatex(text) {
  if (!text) return ""

  // Normalize CRLF to LF, then strip any remaining bare CR. A stray \r
  // mid-word (e.g. between \i and nt from a bad stream chunk) splits
  // KaTeX control-sequence tokenization just like invisible chars do.
  text = text.replace(/\r\n/g, "\n").replace(/\r/g, "")

  // Strip invisible / formatting / combining chars (see above).
  text = text.replace(INVISIBLE_CHARS, "")

  // Convert \( ... \) to $ ... $ for inline math
  text = text.replace(/\\\((.+?)\\\)/g, (_, math) => `$${math}$`)

  // Convert \[ ... \] to $$ ... $$ for block math (may span lines)
  text = text.replace(/\\\[([\s\S]*?)\\\]/g, (_, math) => `\n$$${math.trim()}$$\n`)

  // Ensure $$ blocks are surrounded by blank lines for proper parsing
  text = text.replace(/([^\n])(\n\$\$)/g, "$1\n$2")
  text = text.replace(/(\$\$\n)([^\n])/g, "$1\n$2")

  return text
}

// Catches both inline (<span class="katex-error">) and block
// (<p class="katex-block katex-error">) error wrappers emitted by the
// @vscode/markdown-it-katex plugin.
const KATEX_ERROR_RE = /<(span|p) class="(?:katex-block )?katex-error" title="([^"]*)">([\s\S]*?)<\/\1>/g

function decodeHtmlEntities(s) {
  return s
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#039;/g, "'")
}

function renderMarkdown(content) {
  try {
    const html = md.render(content)
    // Replace KaTeX error markers with a compact code-style fallback so
    // the user sees the raw LaTeX, not the parse-error message. The
    // actual error is emitted to the console for debugging.
    return html.replace(KATEX_ERROR_RE, (_match, _tag, titleHtml, bodyHtml) => {
      const latex = decodeHtmlEntities(titleHtml)
      const msg = decodeHtmlEntities(bodyHtml.replace(/<[^>]+>/g, ""))
      // Dump char codes of the first 30 chars — makes it trivial to spot
      // any invisible char that's slipping past the INVISIBLE_CHARS filter.
      const codes = Array.from(latex.slice(0, 30))
        .map((c) => `${c === "\n" ? "\\n" : c === "\r" ? "\\r" : c}(0x${c.codePointAt(0).toString(16).toUpperCase()})`)
        .join(" ")
      console.warn(`[MarkdownRenderer] KaTeX parse error for ${JSON.stringify(latex)}: ${msg}\n  chars: ${codes}`)
      // titleHtml is already HTML-escaped so it's safe to embed as-is.
      return `<code class="katex-fallback">${titleHtml}</code>`
    })
  } catch (err) {
    console.warn("[MarkdownRenderer] markdown-it render failed, falling back to escaped text:", err)
    return md.render(content.replace(/\$/g, "\\$"))
  }
}

// Reuse rendered HTML for the unchanged block prefix of streamed content;
// only the changed tail block re-renders each throttle window.
const incremental = new IncrementalMarkdownRenderer(renderMarkdown)

/*
 * Throttled rendering.
 *
 * `md.render` + `hljs.highlight` is expensive and grows with content
 * length — running it on every streaming chunk (~30 fps) saturates
 * both CPU and GPU (the latter because `v-html` swaps the whole
 * subtree, invalidating every code-block compositor layer).
 *
 * We coalesce rapid updates: the last-requested render runs at most
 * once per THROTTLE_MS, plus a guaranteed trailing render so the
 * final content is always correct. A brand-new mount / cleared
 * content renders synchronously to avoid a flicker of empty output.
 *
 * `shallowRef` avoids deep reactivity on a value that's always
 * replaced whole.
 */
const rendered = shallowRef("")

const THROTTLE_MS = 80 // ~12 fps during streaming; user eye can't tell

let lastRenderAt = 0
let pendingTimer = null
let pendingContent = null

function doRender(content) {
  if (!content) {
    rendered.value = ""
    incremental.reset()
    mediaImages.dispose()
    return
  }
  rendered.value = incremental.render(preprocessLatex(content))
  lastRenderAt = performance.now()
  syncMedia()
}

function scheduleRender(content) {
  pendingContent = content
  if (pendingTimer !== null) return // trailing render will pick up latest content
  const now = performance.now()
  const elapsed = now - lastRenderAt
  if (elapsed >= THROTTLE_MS) {
    // Fast path: cooldown elapsed, render immediately.
    doRender(pendingContent)
    pendingContent = null
    return
  }
  // Schedule trailing render at the end of the cooldown window.
  pendingTimer = setTimeout(() => {
    pendingTimer = null
    const c = pendingContent
    pendingContent = null
    if (c != null) doRender(c)
  }, THROTTLE_MS - elapsed)
}

// Immediate render on first content so the component never mounts empty.
if (props.content) doRender(props.content)

watch(
  () => props.content,
  (content) => scheduleRender(content),
)

// Code blocks get the colors of a language that has just loaded, and new labels;
// names get their pictures.
watch([codeLanguages, () => label("chat.copy") + label("chat.openInCanvas"), () => symbols?.value], () => {
  incremental.reset()
  doRender(props.content)
})

// The blocks kept by `incremental` hold diagrams in the old colours.
const stopThemeWatch = watchPageTheme(globalThis.document, () => {
  incremental.reset()
  redrawMermaid(rootEl.value)
})

onBeforeUnmount(() => {
  stopThemeWatch()
  if (pendingTimer !== null) {
    clearTimeout(pendingTimer)
    pendingTimer = null
  }
  mediaImages.dispose()
})
</script>

<style>
@import "katex/dist/katex.min.css";

.md-content {
  line-height: 1.65;
  word-wrap: break-word;
}

.md-content img {
  display: block;
  max-width: min(65%, 42vw);
  max-height: 35vh;
  width: auto;
  height: auto;
  object-fit: contain;
  border-radius: 0.5rem;
  margin: 0.5rem 0;
}

@supports (max-width: 65cqw) {
  .md-content img {
    max-width: 65cqw;
    max-height: 50cqh;
  }
}
/* A document of its own, not a message: its pictures take the whole width. */
.md-document .md-content img {
  max-width: 100%;
  max-height: none;
}
.md-content p {
  margin-bottom: 0.5em;
}
.md-content p:last-child {
  margin-bottom: 0;
}
.md-content h1,
.md-content h2,
.md-content h3,
.md-content h4,
.md-content h5,
.md-content h6 {
  margin-top: 0.8em;
  margin-bottom: 0.4em;
  font-weight: 600;
  color: var(--color-text);
}
.md-content h1 {
  font-size: 1.3em;
}
.md-content h2 {
  font-size: 1.15em;
}
.md-content h3 {
  font-size: 1.05em;
}
.md-content ul,
.md-content ol {
  margin: 0.4em 0;
  padding-left: 1.5em;
}
.md-content li {
  margin-bottom: 0.2em;
}
.md-content li p {
  margin-bottom: 0.2em;
}
.md-content li.kt-task {
  list-style: none;
}
.md-content .kt-task__box {
  position: relative;
  display: inline-block;
  width: 1em;
  height: 1em;
  margin-left: -1.45em;
  margin-right: 0.45em;
  vertical-align: -0.12em;
  border: 1.5px solid var(--kg-muted);
  border-radius: 0.25em;
}
.md-content .kt-task__box[aria-checked="true"] {
  border-color: var(--kg-mark-sage);
}
.md-content .kt-task__box[aria-checked="true"]::after {
  content: "";
  position: absolute;
  left: 50%;
  top: 50%;
  width: 0.28em;
  height: 0.55em;
  border: solid var(--kg-ink-sage);
  border-width: 0 1.5px 1.5px 0;
  transform: translate(-50%, -60%) rotate(45deg);
}
.md-content hr {
  margin: 0.9em 0;
  border: 0;
  border-top: 1px solid var(--kg-line-strong);
}
.md-content code {
  background: rgba(0, 0, 0, 0.06);
  padding: 0.15em 0.35em;
  border-radius: 4px;
  font-size: 0.9em;
  font-family: var(--font-mono);
  /* Inline code can carry long unbroken tokens (URLs, hashes,
     identifiers).  Without word-break the chat bubble pushes its
     parent layout sideways on mobile. */
  word-break: break-word;
  overflow-wrap: anywhere;
}
html.dark .md-content code {
  background: rgba(255, 255, 255, 0.08);
}
/* KaTeX parse-error fallback — show raw LaTeX in a subdued tone so the
 * user isn't confronted with a red parse-error block. Real errors go to
 * the dev console. */
.md-content code.katex-fallback {
  background: rgba(165, 126, 174, 0.08);
  color: var(--color-text-muted);
  border: 1px dashed rgba(165, 126, 174, 0.35);
  white-space: pre-wrap;
}
.md-content .kt-mermaid[data-state="done"] {
  display: flex;
  justify-content: center;
  overflow-x: auto;
  margin: 0.5rem 0;
}
.md-content .kt-mermaid svg {
  max-width: 100%;
  height: auto;
}
.md-content .code-block {
  margin: 0.6em 0;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--kg-line);
  background: var(--kg-code);
}
.md-content .code-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.35em 0.8em;
  border-bottom: 1px solid var(--kg-line);
  font-size: var(--kt-chat-code-meta-size);
  color: var(--kg-text-2);
  font-family: var(--font-mono);
}
.md-content .code-lang {
  text-transform: lowercase;
  letter-spacing: 0.02em;
}
.md-content .code-pin-btn {
  margin-left: auto;
  margin-right: 0.4em;
}
.md-content .code-copy-btn,
.md-content .code-pin-btn {
  background: transparent;
  border: 1px solid var(--kg-line-strong);
  color: var(--kg-text-2);
  padding: 0.15em 0.6em;
  border-radius: 4px;
  font-size: inherit;
  cursor: pointer;
  font-family: inherit;
  transition:
    background 0.15s,
    border-color 0.15s;
}
.md-content .code-copy-btn:hover,
.md-content .code-pin-btn:hover {
  background: var(--kg-line);
  border-color: var(--kg-muted);
}
.md-content .code-copy-btn.copied {
  background: var(--kg-wash-sage);
  border-color: var(--kg-mark-sage);
  color: var(--kg-ink-sage);
}
.md-content .code-block pre.hljs {
  background: transparent;
  color: var(--kg-text);
  padding: 0.8em 1em;
  overflow-x: auto;
  margin: 0;
  font-size: var(--kt-chat-code-size);
  line-height: var(--kt-chat-code-line-height);
  border-radius: 0;
}
.md-content .code-block pre.hljs code {
  font-size: inherit;
  line-height: inherit;
  background: none;
  padding: 0;
  border-radius: 0;
  color: inherit;
}
/* Legacy fallback for inline pre.hljs without wrapper */
.md-content > pre.hljs {
  background: var(--kg-code);
  color: var(--kg-text);
  padding: 0.8em 1em;
  border-radius: 8px;
  overflow-x: auto;
  margin: 0.5em 0;
  font-size: var(--kt-chat-code-size);
  line-height: var(--kt-chat-code-line-height);
}
.md-content blockquote {
  border-left: 3px solid var(--kg-mark-taaffeite);
  padding-left: 0.8em;
  margin: 0.5em 0;
  color: var(--kg-muted);
}
.md-content strong {
  font-weight: 600;
}
.md-content a {
  color: var(--kg-ink-iolite);
  text-decoration: none;
}
.md-content .kt-mention {
  /* A name stays on one line while it fits. */
  display: inline-block;
  max-width: 100%;
  color: var(--kg-ink-iolite);
  font-weight: 600;
}
.md-content .kt-mention[data-mention] {
  cursor: pointer;
}
.md-content .kt-mention[data-mention]:hover {
  text-decoration: underline;
}
.md-content .kt-symbol {
  display: inline-block;
  width: auto;
  height: 1.45em;
  max-width: 6em;
  max-height: none;
  margin: 0 0.1em;
  border-radius: 0;
  vertical-align: -0.35em;
  object-fit: contain;
}
.md-content .kt-symbol--alone {
  height: 3rem;
  max-width: 9rem;
}
.md-content .kt-symbol--picture {
  height: auto;
  max-width: min(100%, 10rem);
  max-height: 10rem;
  margin: 0.25rem 0.25rem 0.25rem 0;
  border-radius: 8px;
  vertical-align: bottom;
}
.md-content .kt-file-link {
  cursor: pointer;
}

.md-content .kt-file-link:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
  border-radius: 3px;
}

.md-content a:hover {
  text-decoration: underline;
}
.md-content table {
  border-collapse: collapse;
  margin: 0.5em 0;
  font-size: 0.9em;
  display: block;
  /* Tables overflow horizontally inside their own scoped scroller so
     a wide markdown table never pushes the chat bubble (and the rest
     of the layout) sideways on a narrow viewport. ``display: block``
     is the simplest way to make a ``<table>`` honour ``overflow-x``. */
  overflow-x: auto;
  max-width: 100%;
}
.md-content th,
.md-content td {
  border: 1px solid var(--color-border);
  padding: 0.3em 0.6em;
}
.md-content th {
  background: rgba(0, 0, 0, 0.04);
  font-weight: 600;
  /* A short Chinese or Japanese heading keeps its characters on one line. */
  word-break: keep-all;
}
html.dark .md-content th {
  background: rgba(255, 255, 255, 0.04);
}
.md-content .katex-display {
  margin: 0.5em 0;
  overflow-x: auto;
}
.md-content .katex {
  font-size: 1.05em;
}
</style>
