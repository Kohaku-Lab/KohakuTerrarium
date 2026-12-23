/** The published documentation: a page of it in the language of the app. */

const DOCS = "https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs"
const PARTS = ["guides", "concepts", "reference", "tutorials"]
const TRANSLATED = ["zh-CN", "zh-TW"]
const ENGLISH_ONLY = [
  "reference/drive-session-upgrade",
  "reference/module-layout-2.2",
  "reference/session-format-bridge",
]

/** The language the documentation is shown in for a language of the app. */
export const guideLanguage = (locale) => (TRANSLATED.includes(locale) ? locale : "en")

/** The address of a page: a guide by its name alone, others as `concepts/studio`. */
export function guideUrl(name, locale) {
  const path = PARTS.includes(name.split("/")[0]) ? name : `guides/${name}`
  const language = ENGLISH_ONLY.includes(path) ? "en" : guideLanguage(locale)
  return `${DOCS}/${language}/${path}.md`
}
