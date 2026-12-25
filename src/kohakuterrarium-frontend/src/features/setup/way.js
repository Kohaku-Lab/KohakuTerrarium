import { phoneChosen } from "@/features/accounts/hosts/places/useAppPlace"
import { kept } from "@/features/pointing/lessons/lessons"
import { onThisPhone } from "@/platform/device/phoneApp"

/** Whether somebody new in the app of a phone is asked before all else where KT runs. */
export const asksPlace = () =>
  kept.loaded && kept.isNew && !kept.way && !phoneChosen.value && onThisPhone()

/** Whether somebody new is asked first what they want: one creature, or a Gems. */
export function asksWay(view) {
  if (!kept.loaded || !kept.isNew || kept.way || !view?.way) return false
  return view.audience === "owner" || (view.reason === "not_ready" && !view.needed)
}
