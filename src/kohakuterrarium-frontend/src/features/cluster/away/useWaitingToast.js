import { useNotificationsStore } from "@/features/attention/store/notifications"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Says which creatures are removed or stopped only when their machine is back: for
 * the team they are so at once, but they still run there. `waiting` is the list
 * `[{name, machine}]` of the server's answer, `key` the sentence for one machine.
 */
export function useWaitingToast() {
  const { t } = useI18n()
  const notify = useNotificationsStore()

  return function sayWhatWaits(waiting, key) {
    for (const machine of new Set((waiting || []).map((one) => one.machine))) {
      const there = waiting.filter((one) => one.machine === machine)
      const names = there.map((one) => one.name).join(", ")
      notify.push({ level: "info", title: t(key, { names, machine }) })
    }
  }
}
