/** What a message of a channel says on one line, for places that load without a chat. */

import { lineOf } from "@/features/chat/room/rows"
import { translate } from "@/platform/i18n/sessionTexts"
import { useLocaleStore } from "@/platform/i18n/locale"

/** `text → line` in the language of the user. */
export function useLine() {
  const locale = useLocaleStore()
  return (text) => lineOf(text, (key, params) => translate(locale.locale, key, params))
}
