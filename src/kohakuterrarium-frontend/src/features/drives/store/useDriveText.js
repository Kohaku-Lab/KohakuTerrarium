/** The words of the drive pages in the language of the app. */

import { parseActor, standingOf } from "@/features/drives/store/driveStatus"
import { stopWords, wordOf } from "@/features/drives/store/stopWords"
import { waitsLine } from "@/features/drives/store/waitsLine"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

export function useDriveText() {
  const { t: translate, locale } = useI18n()
  const t = (key, params) => translate(`drive.${key}`, params)

  const { why, stoppedLine } = stopWords(translate)

  /** `t` for a value of an open set: the value itself when it has no word. */
  const word = (group, value) => wordOf(translate, `drive.${group}.${value}`, value)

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
    /** The button that raises a money limit by `more` dollars. */
    allow: (more) => translate("chat.stopped.goOn", { more }),
    who,
    why,
    stoppedLine,
    change,
    goesOn,
    word,
    /** What a registration of the server is called; those of packages keep their name. */
    kind: (value) => word("kind", value),
    /** Why it has its status: KT's own reasons in words, those of a creature as it gave them. */
    cause: (value) => word("cause", value),
    status: (value) => word("status", value),
    /** How it stands in a word, or whom it waits for: "Waits for scout and writer". */
    standing: (record) => {
      const stands = standingOf(record)
      return stands === "waits" ? waitsLine(t, record.waits_for) : word("status", stands)
    },
    availability: (value) => word("availability", value),
    ago: (time, now) => relativeTime(time, locale.value, now),
  }
}
