import { useI18n } from "@/platform/i18n/i18n"
import { CLOCK, dateText } from "@/platform/time/dateText"

/** A moment as the page's language writes it: the time today, else the day with the time. */
export function momentLabel(ms, locale, now = new Date()) {
  const date = new Date(ms)
  const today = date.toDateString() === now.toDateString()
  return dateText(date, today ? CLOCK : { month: "short", day: "numeric", ...CLOCK }, locale)
}

const LATER = {
  stop: "machine.stopsThen",
  kill: "machine.stopsThen",
  stop_session: "machine.stopsThen",
  end_session: "machine.endsThen",
  pause: "machine.pausesThen",
}

/**
 * What the page says about a machine that is away, `{nodeId, since}` with `since` null when
 * unknown and `disconnectedAt` when the user disconnected it here, or that is `returning`: there, and starting the session again.
 */
export function useMachineTexts() {
  const { t, locale } = useI18n()
  const time = (machine) => momentLabel(machine.since, locale.value)

  /** The whole sentence: "desk is away since 14:02." */
  function awaySentence(machine) {
    if (machine.formerEnds) return t("lab.history.status.formerEndsHint")
    if (machine.returning && machine.nodeId === "_host") return t("lab.history.status.comingHint")
    if (machine.returning) return t("machine.returning", { machine: machine.nodeId })
    if (machine.disconnectedAt)
      return t("machine.partedSentence", {
        machine: machine.nodeId,
        time: momentLabel(machine.disconnectedAt, locale.value),
      })
    if (!machine.since) return t("machine.away", { machine: machine.nodeId })
    return t("machine.awaySince", { machine: machine.nodeId, time: time(machine) })
  }

  /** Beside the machine's name: "away since 14:02", or why it cannot join. */
  function awayShort(machine) {
    if (machine.returning) return t("lab.history.status.coming")
    if (machine.newer) return t("machine.newer")
    if (machine.disconnectedAt)
      return t("machine.parted", { time: momentLabel(machine.disconnectedAt, locale.value) })
    return machine.since ? t("machine.sinceShort", { time: time(machine) }) : t("machine.awayShort")
  }

  /** Of a creature that cannot be asked: "away since 14:02 · stops once it is back". */
  function absentLine({ awaySince = null, held = "", silent = false, notBack = null }) {
    if (notBack) return t("machine.notBack")
    const line = silent ? t("machine.status.silent") : awayShort({ since: awaySince })
    return LATER[held] ? `${line} · ${t(LATER[held])}` : line
  }

  /** Why a creature of the graph cannot be changed now, "" when it can. */
  function changeWaits(creature) {
    if (creature?.notBack) return t("machine.changeBack")
    return creature?.status === "away" ? t("machine.changeThen", { machine: creature.hostId }) : ""
  }

  /** Of a session whose machine is away, `stopping` as the cluster store tells it. */
  function sessionLine(stopping, machine = null) {
    if (machine?.returning) return t("lab.history.status.coming")
    return t(LATER[stopping] || "lab.history.status.away")
  }

  /** What becomes of the old machine's copy once another one has the session. */
  function onReturn(machine) {
    return t("machine.takeover.onReturn", { machine: machine.nodeId })
  }

  return { awaySentence, awayShort, absentLine, changeWaits, sessionLine, onReturn }
}
