import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { shownStatus, statusKey } from "@/state/sessions/members/creatureStatus"
import { useI18n } from "@/platform/i18n/i18n"

/** The status of a creature of the graph model in words; an away one says since when. */
export function useStatusText() {
  const { t } = useI18n()
  const { absentLine } = useMachineTexts()
  return (creature) =>
    creature.status === "away" ? absentLine(creature) : t(statusKey(shownStatus(creature)))
}
