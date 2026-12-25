/** Which language a page is in before any of its settings are read; the page and its build use it. */

import { LANGUAGES } from "./languages.js"

/** Where a browser keeps the language that was chosen, and its own from the first visit. */
export const CHOSEN = "kt-locale"
export const OWN = "kt.locale.browser"

/** The first of `tags` that is among `languages`, or "". It is written into the page, so it uses nothing else. */
export function spoken(tags, languages) {
  for (const tag of tags) {
    if (/^zh\b/i.test(tag)) return /^zh-(?:hant|tw|hk|mo)\b/i.test(tag) ? "zh-TW" : "zh-CN"
    const [primary] = tag.toLowerCase().split("-")
    if (languages.includes(primary)) return primary
  }
  return ""
}

/**
 * A script for the head of a page that asks at once for the file with the texts of its
 * language, by `files` (language → address), which the start would do only once it runs.
 */
export const textsHint = (files) => `(() => {
  const files = ${JSON.stringify(files)}
  let language = ""
  try {
    language = localStorage.getItem("${CHOSEN}") || localStorage.getItem("${OWN}")
  } catch {}
  const file = files[language || (${spoken})(navigator.languages || [navigator.language], ${JSON.stringify(LANGUAGES)})]
  if (!file) return
  const hint = document.createElement("link")
  hint.rel = "modulepreload"
  hint.crossOrigin = ""
  hint.href = file
  document.head.append(hint)
})()`
