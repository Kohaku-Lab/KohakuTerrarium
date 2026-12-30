/** What a server says in every language of the page, as `said: {locale: text}` beside its
 * English text. English itself is among them only when the page says it plainer than that text. */

import { useLocaleStore } from "@/platform/i18n/locale"

/** The text `of[key]` in the language of the page, English where it is not translated. */
export function inPageLanguage(of, key) {
  return of?.said?.[useLocaleStore().locale] || of?.[key] || ""
}

/** Puts the reason of a refused request into the language of the page. */
export function readSaid(error) {
  const data = error?.response?.data
  if (!data?.said) return
  const { detail } = data
  if (typeof detail === "string") data.detail = inPageLanguage(data, "detail")
  else if (detail)
    data.detail = { ...detail, message: data.said[useLocaleStore().locale] || detail.message }
}
