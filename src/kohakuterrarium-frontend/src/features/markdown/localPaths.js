/**
 * Recognises file paths in chat text: relative or absolute, Windows or POSIX,
 * with an optional `:line`, `:line-range` or `#L10-L20` suffix. A string that
 * could just as well be a URL, a domain, a version, a command or an attribute
 * access is not a path. Pure string rules; nothing here reads a file.
 */

const EXTENSIONS = new Set(
  (
    "py pyi ipynb js mjs cjs jsx ts tsx mts cts vue svelte astro html htm css scss sass less " +
    "json jsonl json5 yaml yml toml ini cfg conf env properties xml svg md mdx markdown rst txt text log " +
    "csv tsv sql graphql proto sh bash zsh fish ps1 psm1 bat cmd c h cc cpp cxx hpp hh cs fs java kt kts " +
    "go rs rb php pl lua swift scala zig nim ex exs erl hs ml clj r jl dart m mm asm s v sv svh vh vhd vhdl xdc sdc tcl " +
    "f90 f95 cmake gradle tf hcl nix lock patch diff tex bib pdf png jpg jpeg gif webp bmp ico avif tif tiff " +
    "mp4 webm mov mkv mp3 wav ogg flac m4a doc docx xls xlsx ppt pptx zip tar gz whl db sqlite parquet npy npz " +
    "safetensors ckpt pt pth onnx gguf kohakutr kohakutr-v4"
  ).split(" "),
)

// Extensions too common as a word, a method or an attribute to stand without a folder or a line.
const NEEDS_FOLDER = new Set("text lock env db s v m pt ex kt".split(" "))
const NEEDS_FOLDER_IN_PROSE = new Set("js ts c h r cs go".split(" "))
const JS_NAMES =
  /^(?:node|vue|next|nuxt|three|d3|react|angular|ember|backbone|chart|p5|alpine|express|discord|moment|pixi|deno|bun|socket)\.js$/i
const ATTRIBUTE_CALLS =
  /^(?:self|this|cls|np|res|resp|req|r|response|request|requests|data|obj|x|df|console|math|torch|logger)\.[a-z]+$/i

const KNOWN_NAMES =
  /^(?:Dockerfile|Containerfile|Makefile|CMakeLists\.txt|Justfile|Procfile|Gemfile|Rakefile|Jenkinsfile|Vagrantfile|LICENSE|CODEOWNERS|go\.mod|go\.sum|\.(?:gitignore|gitattributes|gitmodules|dockerignore|editorconfig|npmrc|nvmrc|prettierrc|prettierignore|eslintrc|eslintignore|bashrc|zshrc|profile|clang-format)|\.env(?:\.[\w-]+)?|[\w-]+\.lock)$/
const BARE_WORDS = /^(?:LICENSE|CODEOWNERS|Procfile|Gemfile)$/

const DOMAIN =
  /^(?:[\w-]+\.)+(?:com|org|net|io|dev|ai|co|app|gg|cn|jp|tw|hk|kr|me|edu|gov|info|xyz|ly|us|uk|de|fr|eu|ru|in|tv|cloud|site|page)(?::\d+)?$/i

const COMMANDS = new Set(
  (
    "python python3 py node npm npx pnpm yarn bun deno uv uvx pip cat less head tail grep rg sed awk ls cd cp mv rm " +
    "mkdir touch chmod git gh docker make cargo go rustc gcc g++ clang bash sh zsh pwsh powershell curl wget pytest ruff black " +
    "vim vi nano code open start kt sudo env export import from def class return const let var if for while echo tar zip " +
    "unzip ffmpeg java javac ruby perl php diff patch source exec run read write edit get post put delete head"
  ).split(" "),
)

const CJK =
  "\\u2e80-\\u303f\\u3040-\\u30ff\\u3100-\\u312f\\u3400-\\u9fff\\uac00-\\ud7af\\uf900-\\ufaff\\uff00-\\uffef"
const LINE = String.raw`:(\d{1,7})(?:[-–](\d{1,7})|:\d{1,7}(?:-\d{1,7})?)?|#L(\d{1,7})(?:-L?(\d{1,7}))?`
const LINE_AT_END = new RegExp(`(?:${LINE}|\\((\\d{1,7})(?:,\\s?\\d{1,7})?\\))$`)
const DRIVE = /^[A-Za-z]:[\\/]/
const SCHEME = /^[a-z][a-z\d+.-]+:/i
const FORBIDDEN = /[<>"|?*\n\r\t\0{}$`]/
const FILE_LIKE = /\.(?:py|js|ts|tsx|jsx|vue|md|json|ya?ml|toml|rs|go|java|cpp|css|html)$/i
const MAX_LENGTH = 400

function splitLine(text) {
  const match = LINE_AT_END.exec(text)
  if (!match) return { path: text, line: null, endLine: null }
  const line = Number(match[1] || match[3] || match[5])
  const end = Number(match[2] || match[4] || 0)
  return {
    path: text.slice(0, match.index),
    line: line || null,
    endLine: end > line ? end : null,
  }
}

function extensionOf(name) {
  const dot = name.lastIndexOf(".")
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : ""
}

/** Whether the words of a spaced string read as one file name rather than a command or a list. */
function readsAsOneName(path) {
  const words = path.split(/ +/)
  if (words.length > 8 || COMMANDS.has(words[0].toLowerCase())) return false
  if (words.some((word) => word.startsWith("-") && word.length > 1)) return false
  if (/[;&=,]/.test(path)) return false
  return !words.slice(0, -1).some((word) => EXTENSIONS.has(extensionOf(word)))
}

const FILE_ADDRESS = /^file:\/\/(?:localhost)?\/(?=([a-z]:|[a-z]%3A)?)/i

/** The path in an address: file:///C:/a%20b.md names C:/a b.md, file:///home/a.md names /home/a.md. */
export function pathOfAddress(address) {
  const text = address.replace(FILE_ADDRESS, (_, drive) => (drive ? "" : "/"))
  try {
    return decodeURIComponent(text)
  } catch {
    // A stray "%" stays literal.
    return text
  }
}

/**
 * Read a whole string as one path. `mode` is where it stands: "prose", "code"
 * (an inline code span or a quoted name, where spaces are allowed) or "link"
 * (a Markdown link target). Returns `{path, line, endLine}` or null.
 */
export function parseLocalPath(text, mode = "code") {
  const raw = String(text ?? "").trim()
  if (FILE_ADDRESS.test(raw)) return parseLocalPath(pathOfAddress(raw), "link")
  if (!raw || raw.length > MAX_LENGTH || FORBIDDEN.test(raw)) return null
  const { path, line, endLine } = splitLine(raw)
  const rest = DRIVE.test(path) ? path.slice(2) : path
  if (!path || rest.includes(":") || /^[\\/]{2}/.test(path) || path.startsWith("@")) return null
  if (path === rest && SCHEME.test(path)) return null
  const spaced = path.includes(" ")
  if (spaced && (mode === "prose" || (mode === "code" && !readsAsOneName(path)))) return null

  const segments = rest.split(/[\\/]/)
  const name = segments[segments.length - 1]
  const folders = segments.slice(0, -1)
  if (!name || segments.some((part) => /^(?:\.{3,}|…+)$/.test(part))) return null
  if (folders.length && DOMAIN.test(segments[0])) return null
  if (folders[0] === "" && segments[1] === "api") return null

  const placed = folders.length > 0 || line != null
  const extension = extensionOf(name)
  if (KNOWN_NAMES.test(name)) {
    if (!placed && mode === "prose" && BARE_WORDS.test(name)) return null
    return { path, line, endLine }
  }
  if (!EXTENSIONS.has(extension) || /^\.+$/.test(name.slice(0, name.lastIndexOf(".")))) return null
  if (mode === "prose") {
    if (JS_NAMES.test(name) || path.includes("@")) return null
    if (folders.some((part) => FILE_LIKE.test(part))) return null
    if (!placed && NEEDS_FOLDER_IN_PROSE.has(extension)) return null
  }
  if (mode !== "link" && !placed) {
    if (NEEDS_FOLDER.has(extension) || ATTRIBUTE_CALLS.test(name)) return null
  }
  return { path, line, endLine }
}

const TOKEN = /[^\s"'“”‘’`<>|*?()[\]{}（）「」『』【】《》〈〉，。、；：！？,;…=]+/g
const QUOTED = /"([^"\n]{3,300})"|“([^”\n]{3,300})”|「([^」\n]{3,300})」|『([^』\n]{3,300})』/g
const LEADING_CJK = new RegExp(`^[${CJK}]+(?=[A-Za-z0-9_.~])`)
const CJK_FIRST = new RegExp(`^[${CJK}]`)
const FILE_THEN_CJK = new RegExp(`\\.[A-Za-z0-9]{1,10}(?:${LINE})?(?=[${CJK}])`)
const ANCHORED_FOLDER = /^(?:[A-Za-z]:[\\/]|~?\/[^\\/]+[\\/])[^\\/]/

/** Split a token where a file name runs straight into CJK text ("a.py裡的b.py"). */
function piecesOf(token, start) {
  const pieces = []
  let rest = token
  let at = start
  for (;;) {
    const cut = FILE_THEN_CJK.exec(rest)
    if (!cut) break
    const end = cut.index + cut[0].length
    pieces.push({ text: rest.slice(0, end), start: at })
    rest = rest.slice(end)
    at += end
  }
  pieces.push({ text: rest, start: at })
  return pieces
}

function readPiece(piece, text) {
  let { text: body, start } = piece
  const trimmed = body.replace(/[.:!?~]+$/, "")
  body = trimmed || body
  const lead = LEADING_CJK.exec(body)
  // In 清單.md the name itself is CJK; in 看.gitignore only the word before it is.
  if (
    lead &&
    (body[lead[0].length] !== "." || parseLocalPath(body.slice(lead[0].length), "prose"))
  ) {
    body = body.slice(lead[0].length)
    start += lead[0].length
  } else if (CJK_FIRST.test(body)) {
    // A name that starts in CJK is told apart from the sentence only by a space, a bracket, a colon or a list.
    const whole = /[\\/]/.test(body) && text.trim() === body
    if (!whole && (start === 0 || !/[\s"'“‘「『（(【《[：、]/.test(text[start - 1]))) return null
  }
  const found = parseLocalPath(body, "prose")
  return found && { ...found, start, end: start + body.length }
}

const HAS_CJK = new RegExp(`[${CJK}]`)

/** Whether `text`, which a linkifier takes for a web address, is a file with a CJK name. */
export const isCjkFileName = (text) => HAS_CJK.test(text) && EXTENSIONS.has(extensionOf(text))

/** Every path in a run of prose, in order: `[{path, line, endLine, start, end}]`. */
export function findLocalPaths(text) {
  const found = []
  if (!/[./\\:]/.test(text)) return found
  const taken = []
  for (const match of text.matchAll(QUOTED)) {
    const inner = match[1] ?? match[2] ?? match[3] ?? match[4]
    if (!inner.includes(" ") || !/[\\/]/.test(inner)) continue
    const path = parseLocalPath(inner, "code")
    if (!path) continue
    const start = match.index + 1
    found.push({ ...path, start, end: start + inner.length })
    taken.push([match.index, match.index + match[0].length])
  }
  let previous = null
  for (const match of text.matchAll(TOKEN)) {
    const token = match[0]
    const start = match.index
    const before = previous
    previous = { token, end: start + token.length }
    if (taken.some(([from, to]) => start >= from && start < to)) continue
    // The tail of an unquoted absolute path with a space in it is not a relative path.
    const tail =
      before &&
      before.end + 1 === start &&
      ANCHORED_FOLDER.test(before.token) &&
      !parseLocalPath(before.token, "prose")
    // Glued to a wildcard, a variable or a bracket, it is only part of a name.
    if (/[*?$|}\])>]/.test(text[start - 1] || "")) continue
    if (tail || /^(?!file:)[a-z][a-z\d+.-]+:\/\//i.test(token)) continue
    for (const piece of piecesOf(token, start)) {
      const path = readPiece(piece, text)
      if (path) found.push(path)
    }
  }
  return found.sort((a, b) => a.start - b.start)
}
