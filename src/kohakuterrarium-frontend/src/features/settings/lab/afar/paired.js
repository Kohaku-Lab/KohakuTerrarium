import { computed } from "vue"

import { useAdminStore } from "@/features/accounts/store/admin"
import { useAuthStore } from "@/platform/hosts/auth"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"
import { openingsOf } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import "@/platform/i18n/settingsTexts"

/**
 * What the list of machines says of those with a key of their own: `own` by name, `others`
 * of other accounts. Each has `said` for one that is not connected, and `command` when it
 * looks for this computer at an address of before.
 */
export function usePairedMachines() {
  const { t } = useI18n()
  const locale = useLocaleStore()
  const remote = useRemoteAccessStore()
  const auth = useAuthStore()
  const admin = useAdminStore()
  const side = computed(() => remote.status?.machines)

  function said(machine) {
    if (machine.connected) return t("remote.device.connected")
    return machine.came
      ? t("afar.paired.used", { time: relativeTime(machine.used_at * 1000, locale.locale) })
      : t("afar.paired.never")
  }
  const isLost = (machine) =>
    side.value.state === "open" &&
    !machine.connected &&
    openingsOf(side.value).every((one) => one.address !== machine.address)
  const all = computed(() =>
    (side.value?.machines || []).map((machine) => ({
      ...machine,
      owner: admin.users.find((user) => user.id === machine.account)?.username || "",
      said: said(machine),
      command: isLost(machine) ? `kt join ${side.value.address_shown}` : "",
    })),
  )
  const isOwn = (machine) => machine.account == null || machine.account === auth.currentUser?.id
  const own = computed(() =>
    Object.fromEntries(all.value.filter(isOwn).map((machine) => [machine.name, machine])),
  )
  const others = computed(() => all.value.filter((machine) => !isOwn(machine)))
  return { own, others }
}
