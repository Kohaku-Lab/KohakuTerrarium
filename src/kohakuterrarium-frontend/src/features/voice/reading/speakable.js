/**
 * What is read of an answer: its sentences as they are, of all else only what it is, since
 * it stands on the screen. Pure; `t` gives the few words that are added.
 */

import { fencedLanguage } from "@/features/voice/reading/fences"
import { plainText } from "@/state/message/plainText"

const FENCE = /^\s*(`{3,}|~{3,})\s*([\w+#.-]*)/
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$/
const MATH_BLOCK = /^\s*\$\$/
const PICTURE = /!\[([^\]]*)\]\([^)]*\)/g
const FORMULA = /\$\$[^$]+\$\$|\\\(.+?\\\)|\\\[.+?\\\]/g
const ADDRESS = /<?https?:\/\/([^/\s<>)]+)[^\s<>)，。；、]*/g
/** A path with at least one folder, and the line a tool put behind it. */
const PATH = /(?:[A-Za-z]:[\\/]|~?[\\/]|\.{1,2}[\\/])?(?:[\w.@+-]+[\\/])+([\w.@+-]*[\w@+-])[\\/]?/g
const LINE = /(\w\.\w+):(\d+)(?:-(\d+))?(?::\d+)?\b/g
const PICTOGRAPHS =
  /[\p{Extended_Pictographic}\u{1f1e6}-\u{1f1ff}\u{1f3fb}-\u{1f3ff}\ufe0f\u200d]+/gu
/** A sentence is not longer than this: some browsers stop in the middle of a long one. */
const LONG = 180

const cellsOf = (line) =>
  line
    .trim()
    .replace(/^\||\|$/g, "")
    .split(/(?<!\\)\|/)
    .map((cell) => plainText(cell).trim())

/** The file a path leads to; "and/or", "3/4" and "Linux/macOS" are no paths. */
const fileOf = (path, name) =>
  /^(?:[.~/\\]|[A-Za-z]:)/.test(path) || name.includes(".") || /[/\\].+[/\\]./.test(path)
    ? name
    : path

/** What one line without code blocks says. */
function lineSaid(line, t) {
  const text = line
    .replace(PICTURE, (_, alt) => (alt.trim() ? t("voice.say.picture", { name: alt.trim() }) : ""))
    .replace(FORMULA, () => t("voice.say.formula"))
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<\/?[a-z][^>]*>/gi, "")
  return plainText(text)
    .replace(ADDRESS, (_, host) => host.replace(/^www\./, ""))
    .replace(PATH, fileOf)
    .replace(LINE, (_, name, from, to) =>
      to ? t("voice.say.lines", { name, from, to }) : t("voice.say.line", { name, line: from }),
    )
    .replace(PICTOGRAPHS, " ")
    .replace(/(\w)_+(?=\w)/g, "$1 ")
    .replace(/\s+/g, " ")
    .trim()
}

/** The parts of `text` in their order: `{ kind: "text" | "code" | "table" | "formula", lines, language }`. */
function partsOf(text) {
  const parts = []
  const lines = String(text ?? "").split("\n")
  for (let i = 0; i < lines.length; i++) {
    const fence = FENCE.exec(lines[i])
    if (fence) {
      const inside = []
      while (++i < lines.length && !lines[i].trim().startsWith(fence[1])) inside.push(lines[i])
      parts.push({ kind: "code", lines: inside, language: fence[2] })
    } else if (MATH_BLOCK.test(lines[i]) && !/\$\$.+\$\$/.test(lines[i])) {
      while (++i < lines.length && !lines[i].includes("$$"));
      parts.push({ kind: "formula", lines: [] })
    } else if (lines[i].includes("|") && TABLE_RULE.test(lines[i + 1] ?? "")) {
      const rows = [lines[i]]
      for (i += 2; i < lines.length && lines[i].includes("|"); i++) rows.push(lines[i])
      i--
      parts.push({ kind: "table", lines: rows })
    } else parts.push({ kind: "text", lines: [lines[i]] })
  }
  return parts
}

function partSaid({ kind, lines, language }, t) {
  if (kind === "code") {
    const n = lines.filter((line) => line.trim()).length
    if (!n) return ""
    const name = fencedLanguage(language)
    return t(name ? "voice.say.code" : "voice.say.codeOnly", { n, language: name })
  }
  if (kind === "formula") return t("voice.say.formulaAlone")
  if (kind === "table") {
    const columns = cellsOf(lines[0]).filter(Boolean).join(t("voice.say.comma"))
    return t("voice.say.table", { n: lines.length - 1, columns })
  }
  return lineSaid(lines[0], t)
}

/** The end of a sentence; a dot ends one only before a gap or a Chinese character. */
const END = /[。！？…]+[”’」』)）]*|[.!?]+["”’)）]*(?=\s|$|[\u2e80-\uffef])/g

/** `text` in pieces not longer than `LONG`, cut after a sentence, else after a comma or a word. */
function sentences(text) {
  const ends = [...text.matchAll(END)].map((mark) => mark.index + mark[0].length)
  const all = [0, ...ends].map((from, i) => text.slice(from, ends[i] ?? text.length).trim())
  return all.filter(Boolean).flatMap(cut)
}

function cut(text) {
  if (text.length <= LONG) return [text]
  const head = text.slice(0, LONG)
  const at = Math.max(
    ...["，", "、", "；", "：", ", ", "; "].map((mark) => head.lastIndexOf(mark) + mark.length),
  )
  const end = at > LONG / 3 ? at : head.lastIndexOf(" ") > LONG / 3 ? head.lastIndexOf(" ") : LONG
  return [text.slice(0, end).trim(), ...cut(text.slice(end).trim())]
}

/** The sentences that are read of `markdown`. */
export function speakable(markdown, t) {
  return partsOf(markdown)
    .map((part) => partSaid(part, t))
    .filter((said) => /[\p{L}\p{N}]/u.test(said))
    .flatMap(sentences)
}

const SCRIPTS = [
  ["ko", /\p{Script=Hangul}/gu],
  ["ja", /[\p{Script=Hiragana}\p{Script=Katakana}]/gu],
]

/** The language `text` is written in, by its letters; `locale` decides where they do not. */
export function languageOf(text, locale) {
  const han = (text.match(/\p{Script=Han}/gu) || []).length
  const latin = (text.match(/[A-Za-z]{2,}/g) || []).length
  for (const [language, letters] of SCRIPTS)
    if ((text.match(letters) || []).length > (han + latin) / 8) return language
  if (han > latin / 2) return locale.startsWith("zh") || locale === "ja" ? locale : "zh-TW"
  return /^(zh|ja|ko)/.test(locale) ? "en" : locale
}
