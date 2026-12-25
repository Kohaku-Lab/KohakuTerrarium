import { computed, toValue } from "vue"

import { silenceOf, silenceText } from "@/features/chat/tools/silence"
import { useI18n } from "@/platform/i18n/i18n"
import { useNow } from "@/platform/time/useNow"

/**
 * While a service has the request of the creature of `tabKey` and has not begun
 * to answer: the `line` that says so with the time, "" otherwise, and the
 * `actions` beside it, to stop the turn.
 */
export function useSilence(tabKey, chat) {
  const { t } = useI18n()
  const now = useNow(1000)
  const line = computed(() => silenceText(silenceOf(toValue(chat), toValue(tabKey)), t, now.value))
  const actions = computed(() => [
    { label: t("chat.stopGeneration"), run: () => toValue(chat).interrupt(toValue(tabKey)) },
  ])
  return { line, actions }
}
