/** The words of the drive pages in the language of the app. */

import { parseActor } from "@/features/drives/store/driveStatus"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

export function useDriveText() {
  const { t: translate, locale } = useI18n()
  const t = (key, params) => translate(`drive.${key}`, params)

  /** `t` for a value of an open set: the value itself when it has no word. */
  function word(group, value) {
    const text = t(`${group}.${value}`)
    return text === `drive.${group}.${value}` ? String(value || "—") : text
  }

  /** An actor for the reader; `names` maps creature ids to names. */
  function who(actor, names) {
    const { kind, identity } = parseActor(actor)
    if (kind === "user") return t("who.you")
    if (kind === "system") return "KT"
    return names?.get(identity) || identity || "—"
  }

  /** Who gave the drive its status, and when; "" while it only was started. */
  function change(record, names, now) {
    const { what, by, at } = record.status_change || {}
    if (!what || what === "started") return ""
    return `${t(`change.${what}`, { who: who(by, names) })} · ${relativeTime(at, locale.value, now)}`
  }

  /** When a drive goes on whose last turns got nothing done; "" for any other. */
  function goesOn(record, now) {
    const at = Date.parse(record.goes_on_at || "")
    if (!(at > now)) return ""
    // Less than a minute reads as a minute, not as "now".
    const when = new Date(Math.max(at, now + 60_000)).toISOString()
    return t("goesOn", { when: relativeTime(when, locale.value, now) })
  }

  return {
    t,
    who,
    change,
    goesOn,
    word,
    status: (value) => word("status", value),
    availability: (value) => word("availability", value),
    ago: (time, now) => relativeTime(time, locale.value, now),
  }
}
