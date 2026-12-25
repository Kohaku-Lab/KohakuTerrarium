/** Follows what the other accounts of the server give the user, and tells of it. */

import { computed, onScopeDispose, watch } from "vue"

import { pearlTab } from "@/features/canvas/alone/pearlTab"
import { keptPush } from "@/features/attention/push/kept"
import { tellAttention } from "@/features/attention/store/attention"
import { claim } from "@/features/attention/store/claim"
import { clearGiven } from "@/features/attention/store/noticeWorker"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import { useGivenStore } from "@/features/accounts/giving/given"
import { openSaved } from "@/features/history/list/openSaved"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { followKinds } from "@/platform/ws/serverChanges/useServerChanged"

const TOLD = "kt.given.told"

/**
 * One notice for each copy, which stays until the user opens or closes it; only then the
 * server knows it as seen, so one that came meanwhile is told of at the next visit.
 */
export function useGiven() {
  const { t } = useI18n()
  const auth = useAuthStore()
  const store = useGivenStore()
  const notifications = useNotificationsStore()
  const tabs = useTabsStore()
  // The toasts that stand, by the id of the copy.
  const shown = new Map()
  let stop = null

  function open(one) {
    if (one.kind === "session") return openSaved({ key: one.session, label: one.title })
    tabs.openTab(pearlTab(one))
  }

  /** Whether a tab shows the copy, as after a tap on its notification. */
  function isOpen(one) {
    if (one.kind !== "session") return tabs.isOpen(pearlTab(one).id)
    const isIt = (tab) =>
      (tab.kind === "session-viewer" ? tab.name : tab.saved_name) === one.session
    return tabs.tabs.some(isIt)
  }

  function tell(one) {
    const title = t(`give.got.${one.kind}`, { name: one.by })
    const run = () => open(one)
    shown.set(
      one.id,
      notifications.push({
        title,
        body: one.title,
        timeoutMs: 0,
        actions: [{ label: t("common.open"), run }],
        onClose() {
          if (shown.delete(one.id)) store.seen([one.id]).catch(() => {})
        },
      }),
    )
    if (document.hidden && claim(TOLD, one.id)) {
      const look = () => {
        run()
        notifications.dismiss(shown.get(one.id))
      }
      tellAttention({ title, body: one.title, open: look, wish: "given" })
    }
  }

  /** Take a notice away without calling the copy seen. */
  function withdraw(id) {
    const toast = shown.get(id)
    shown.delete(id)
    notifications.dismiss(toast)
  }

  watch(
    () => store.given,
    (given) => {
      const fresh = given.filter((one) => !one.seen)
      const ids = new Set(fresh.map((one) => one.id))
      for (const id of [...shown.keys()]) if (!ids.has(id)) withdraw(id)
      for (const one of fresh.reverse()) if (!shown.has(one.id) && !isOpen(one)) tell(one)
      if (keptPush()) clearGiven(ids).catch(() => {})
    },
  )

  const opened = computed(() => store.given.filter((one) => !one.seen && isOpen(one)))
  watch(opened, (ones) => {
    if (ones.length) store.seen(ones.map((one) => one.id)).catch(() => {})
  })

  const read = () => store.loadGiven().catch(() => {})
  watch(
    () => (auth.multiUserEnabled && auth.currentUser?.id) || null,
    (user) => {
      stop?.()
      stop = null
      store.reset()
      if (!user) return
      void read()
      store.loadPeople().catch(() => {})
      stop = followKinds(["given"], read)
    },
    { immediate: true },
  )
  onScopeDispose(() => stop?.())
}
