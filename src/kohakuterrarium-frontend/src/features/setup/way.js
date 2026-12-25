import { kept } from "@/features/pointing/lessons/lessons"

/** Whether somebody new is asked first what they want: one creature, or a Gems. */
export function asksWay(view) {
  if (!kept.loaded || !kept.isNew || kept.way || !view?.way) return false
  return view.audience === "owner" || (view.reason === "not_ready" && !view.needed)
}
