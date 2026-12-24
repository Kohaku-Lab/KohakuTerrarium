import { messages } from "@/platform/i18n/locales"
import { interpolate } from "@/platform/i18n/i18n"

/**
 * What a problem of a chat app says in `locale`: by its key as the package of `app` has it, as
 * KT has it for what it says itself, else the English sentence.
 */
export function problemText(problem, app, locale) {
  const { text, key, values } = problem
  const said =
    key && (app?.errors_i18n?.[locale]?.[key] ?? messages[locale]?.[`gems.chat.refused.${key}`])
  return said ? interpolate(said, values) : text
}
