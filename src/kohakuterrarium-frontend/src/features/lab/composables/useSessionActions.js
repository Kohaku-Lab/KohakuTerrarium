/**
 * What the lab does to one running session: open its chat or inspector tab,
 * and stop it, after asking while a creature works.
 */

import { ElMessage } from "element-plus"

import { ElMessageBox } from "@/design/dialog/questions"
import { useWaitingToast } from "@/features/cluster/away/useWaitingToast"
import { useClusterStore } from "@/state/machines/cluster"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useRoomsStore } from "@/state/rooms/rooms"
import { useTabsStore } from "@/state/tabs/tabs"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

export function useSessionActions() {
  const { t } = useI18n()
  const tabs = useTabsStore()
  const live = useGraphLiveStore()
  const rooms = useRoomsStore()
  const sayWhatWaits = useWaitingToast()

  /** Open its conversation, or the channel in which something was said that the user has not seen. */
  function openChat(session) {
    const room = rooms.newIn(session.id) ? rooms.newestOf(session.id).name : ""
    const initialTab = room && `ch:${room}`
    tabs.openSurface(session.id, "chat", { config_name: session.name, ...(room && { initialTab }) })
  }

  function openInspector(session) {
    tabs.openSurface(session.id, "inspector", { config_name: session.name })
  }

  async function stop(session) {
    if (session.counts.busy) {
      try {
        await ElMessageBox.confirm(
          t("graph.confirm.stopSessionBody", { n: session.size }),
          t("graph.confirm.stopSession", { name: session.name }),
          {
            type: "warning",
            confirmButtonText: t("graph.action.stopSession"),
            cancelButtonText: t("graph.action.cancel"),
          },
        )
      } catch {
        return
      }
    }
    try {
      const stopped = await sessionAPI.stopActive(session.id)
      sayWhatWaits(stopped?.waiting, "machine.stoppedLater")
      if (stopped?.waiting?.length) void useClusterStore().refreshAway()
      await live.refresh()
    } catch (err) {
      ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
    }
  }

  return { openChat, openInspector, stop }
}
