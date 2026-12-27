<template>
  <div ref="rootEl" class="md-content" @click="onClick" @keydown.enter="onEnter" @keydown.space="onSpace" />
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useChatLabels } from "./chatLabels.js"
import { copyText } from "@/platform/clipboard/clipboard.js"
import { createBlockDom } from "./blockDom.js"
import { codeLanguages } from "./code/codeHighlight.js"
import { useCodePin } from "./code/codePin.js"
import { resolvePlatformLink } from "@/platform/links/externalLinks.js"
import { openDrawing, openImageLightbox } from "@/platform/links/imageLightbox.js"
import { fileLinkTarget, useFileLinks } from "./fileLinks.js"
import { hasFormula, mathParts } from "./math.js"
import { markdownEngine } from "./markdownEngine.js"
import { createBlockRenderer } from "./markdownBlocks.js"
import { createMarkdownMediaResolver, useMediaResolver } from "./media/mediaResolver.js"
import { mentionTarget, useMentions } from "./mentions.js"
import { hydrateMermaid, redrawMermaid, watchPageTheme } from "./code/mermaidRender.js"
import { useStickers } from "./stickers.js"
import { useSymbols } from "./symbols.js"
import "./code/code-theme.css"

const props = defineProps({
  content: { type: String, default: "" },
  // Nothing more is added to ``content``: it is drawn without a wait.
  whole: { type: Boolean, default: false },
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
const stickers = useStickers()
const label = useChatLabels()

/** The pictures that open large. */
const PICTURE = "img:not(.kt-symbol, a img)"

// Pictures inside the text take their address from the media resolver, like every other picture.
const mediaImages = createMarkdownMediaResolver(useMediaResolver())
function syncMedia() {
  nextTick(() => {
    mediaImages.resolve(rootEl.value)
    for (const image of rootEl.value?.querySelectorAll(PICTURE) || []) {
      image.tabIndex = 0
      image.setAttribute("role", "button")
    }
    hydrateMermaid(rootEl.value, label("chat.drawing"))
  })
}

const md = markdownEngine({ breaks: props.breaks, pinnable: !!pinHandler, origin: props.origin, openFile, mentions, symbols, stickers, label })

function onEnter(e) {
  const file = openFile && fileLinkTarget(e.target)
  const name = mentions && mentionTarget(e.target)
  if (file) openFile(file)
  else if (name) mentions.open(name)
  else openPicture(e.target)
}

function onSpace(e) {
  if (openPicture(e.target)) e.preventDefault()
}

/** Shows the picture or drawing at `target` over the page; false where there is none. */
function openPicture(target) {
  const drawing = target.closest?.('.kt-mermaid[data-state="done"]')?.querySelector("svg")
  if (drawing) openDrawing(drawing)
  else if (target.matches?.(PICTURE)) openImageLightbox(target.src)
  else return false
  return true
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
  // A relative link that belongs to no known server leads nowhere instead of
  // replacing the page.
  if (e.defaultPrevented) return
  const anchor = e.target.closest?.("a[href]")
  if (!anchor) {
    openPicture(e.target)
    return
  }
  const href = anchor.getAttribute("href")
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

/** Shows formulas that KaTeX cannot read as they were written; the error goes to the console. */
function showBadFormulas(html) {
  return html.replace(KATEX_ERROR_RE, (_match, _tag, titleHtml, bodyHtml) => {
    const latex = decodeHtmlEntities(titleHtml)
    const msg = decodeHtmlEntities(bodyHtml.replace(/<[^>]+>/g, ""))
    // The codes of the first characters show an invisible one that INVISIBLE_CHARS let through.
    const codes = Array.from(latex.slice(0, 30))
      .map((c) => `${c === "\n" ? "\\n" : c === "\r" ? "\\r" : c}(0x${c.codePointAt(0).toString(16).toUpperCase()})`)
      .join(" ")
    console.warn(`[MarkdownRenderer] KaTeX parse error for ${JSON.stringify(latex)}: ${msg}\n  chars: ${codes}`)
    // titleHtml is already HTML-escaped so it's safe to embed as-is.
    return `<code class="katex-fallback">${titleHtml}</code>`
  })
}

const renderer = createBlockRenderer(md, showBadFormulas)

function renderBlocks(content) {
  try {
    return renderer.render(content)
  } catch (err) {
    console.warn("[MarkdownRenderer] markdown-it render failed, falling back to escaped text:", err)
    renderer.reset()
    return [md.render(content.replace(/\$/g, "\\$"))]
  }
}

/*
 * Throttled rendering.
 *
 * `md.render` + `hljs.highlight` is expensive and grows with content
 * length — running it on every streaming chunk (~30 fps) saturates
 * the CPU.
 *
 * We coalesce rapid updates: the next render waits in proportion to
 * how long the last one took, at most LONGEST_WAIT_MS, plus a guaranteed
 * trailing render so the final content is always correct. A brand-new
 * mount, cleared content and one that is `whole` render synchronously.
 */
const draw = createBlockDom()
let blocks = []

function show(next) {
  blocks = next
  if (rootEl.value) draw(rootEl.value, blocks, { whole: props.whole })
}

const LONGEST_WAIT_MS = 80
// Drawing takes at most one part in this many of the time.
const DRAW_SHARE = 4

let lastRenderAt = 0
let wait = 0
let pendingTimer = null
let pendingContent = null

function doRender(content) {
  if (!content) {
    show([])
    renderer.reset()
    mediaImages.dispose()
    return
  }
  const started = performance.now()
  show(renderBlocks(preprocessLatex(content)))
  lastRenderAt = performance.now()
  wait = Math.min(LONGEST_WAIT_MS, (lastRenderAt - started) * DRAW_SHARE)
  syncMedia()
}

function scheduleRender(content) {
  pendingContent = content
  if (pendingTimer !== null) return // trailing render will pick up latest content
  const now = performance.now()
  const elapsed = now - lastRenderAt
  if (elapsed >= wait) {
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
  }, wait - elapsed)
}

function drawNow(content) {
  clearTimeout(pendingTimer)
  pendingTimer = pendingContent = null
  doRender(content)
}

// Immediate render on first content so the component never mounts empty.
if (props.content) doRender(props.content)
onMounted(() => show(blocks))

watch(
  () => [props.content, props.whole],
  ([content, whole], [before]) => {
    if (!whole) scheduleRender(content)
    else if (content !== before || pendingTimer !== null) drawNow(content)
  },
)

const FENCE = /^[ \t>*+\d.-]*(?:```|~~~)/m
const drawnWith = [
  // What came after the text that needs it: the colors of a language, and formulas.
  () => FENCE.test(props.content) && codeLanguages.value,
  () => !!mathParts.value && hasFormula(preprocessLatex(props.content)),
]

// Code blocks get new labels, and names their pictures.
watch([...drawnWith, () => label("chat.copy") + label("chat.openInCanvas"), () => symbols?.value, () => stickers?.shown.value], () => {
  renderer.reset()
  doRender(props.content)
})

// The blocks kept by `renderer` hold diagrams in the old colours.
const stopThemeWatch = watchPageTheme(globalThis.document, () => {
  renderer.reset()
  redrawMermaid(rootEl.value, label("chat.drawing"))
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
    max-width: min(100%, 65cqw);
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
/* Said here, since a page around it may take the signs off its own lists. */
.md-content ul {
  list-style: disc;
}
.md-content :is(ul, ol) ul {
  list-style: circle;
}
.md-content :is(ul, ol) :is(ul, ol) ul {
  list-style: square;
}
.md-content ol {
  list-style: decimal;
}
.md-content ol[data-digits="3"] {
  padding-left: 2.6em;
}
.md-content ol[data-digits="4"] {
  padding-left: 3.2em;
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
.md-content :is(.kt-mermaid[data-state="done"], img:not(.kt-symbol)) {
  cursor: zoom-in;
}
.md-content a img {
  cursor: inherit;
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
  flex-wrap: wrap;
  row-gap: 0.3em;
  align-items: center;
  justify-content: flex-end;
  padding: 0.35em 0.8em;
  border-bottom: 1px solid var(--kg-line);
  font-size: var(--kt-chat-code-meta-size);
  color: var(--kg-text-2);
  font-family: var(--font-mono);
}
.md-content .code-lang {
  margin-right: auto;
  padding-right: 0.8em;
  text-transform: lowercase;
  letter-spacing: 0.02em;
}
.md-content .code-pin-btn {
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
  white-space: nowrap;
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
/* The user's own name is amber: somebody waits for them. */
.md-content .kt-mention--me {
  color: var(--kg-ink-amber);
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
.md-content .kt-sticker {
  width: 10rem;
  height: 10rem;
  max-width: 100%;
  max-height: none;
  margin: 0.25rem 0;
  border-radius: 0;
  object-fit: contain;
}
.md-content p:empty {
  display: none;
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
.md-content .md-cell-long {
  min-width: 9em;
}
.md-content .md-cell-short {
  white-space: nowrap;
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
