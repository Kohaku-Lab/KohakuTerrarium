/** The words of the drive pages in the language of the app. */

import { useI18n } from "@/utils/i18n"
import { relativeTime } from "@/utils/relativeTime"

export function useDriveText() {
  const { t: translate, locale } = useI18n()
  const t = (key, params) => translate(`drive.${key}`, params)

  /** `t` for a value of an open set: the value itself when it has no word. */
  function word(group, value) {
    const text = t(`${group}.${value}`)
    return text === `drive.${group}.${value}` ? String(value || "—") : text
  }

  return {
    t,
    word,
    status: (value) => word("status", value),
    availability: (value) => word("availability", value),
    ago: (time, now) => relativeTime(time, locale.value, now),
  }
}
