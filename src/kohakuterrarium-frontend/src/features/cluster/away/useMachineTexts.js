import { useI18n } from "@/platform/i18n/i18n"

/** A moment as the page's language writes it: the time today, else the day with the time. */
export function momentLabel(ms, locale, now = new Date()) {
  const date = new Date(ms)
  const time = { hour: "2-digit", minute: "2-digit" }
  const today = date.toDateString() === now.toDateString()
  return date.toLocaleString(locale || undefined, {
    ...(today ? {} : { month: "short", day: "numeric" }),
    ...time,
  })
}

/** What the page says about a machine that is away, `{nodeId, since}` with `since` null when unknown. */
export function useMachineTexts() {
  const { t, locale } = useI18n()
  const time = (machine) => momentLabel(machine.since, locale.value)

  /** The whole sentence: "desk is away since 14:02." */
  function awaySentence(machine) {
    if (!machine.since) return t("machine.away", { machine: machine.nodeId })
    return t("machine.awaySince", { machine: machine.nodeId, time: time(machine) })
  }

  /** Beside the machine's name: "away since 14:02". */
  function awayShort(machine) {
    return machine.since ? t("machine.sinceShort", { time: time(machine) }) : t("machine.awayShort")
  }

  /** What becomes of the old machine's copy once another one has the session. */
  function onReturn(machine) {
    return t("machine.takeover.onReturn", { machine: machine.nodeId })
  }

  return { awaySentence, awayShort, onReturn }
}
