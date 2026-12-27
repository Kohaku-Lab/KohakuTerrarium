import { phoneChosen } from "@/features/accounts/hosts/places/useAppPlace"
import { kept } from "@/features/pointing/lessons/kept"
import { onThisPhone } from "@/platform/device/phoneApp"
import { setup, stepsOpen, unfinished, wasFine } from "@/state/setup/state"

/** Whether somebody new in the app of a phone is asked before all else where KT runs. */
export const asksPlace = () =>
  kept.loaded && kept.isNew && !kept.way && !phoneChosen.value && onThisPhone()

/** Whether somebody new is asked first what they want: one creature, or a Gems. */
export function asksWay(view) {
  if (!kept.loaded || !kept.isNew || kept.way || !view?.way) return false
  return view.audience === "owner" || (view.reason === "not_ready" && !view.needed)
}

/** Whether the empty lab shows setup, or a question of it, in place of its start button. */
export const showsSetup = (view) =>
  Boolean(view && (unfinished(view) || stepsOpen.value || asksWay(view) || asksPlace()))

/** Whether the owner of this KT has no model yet. */
export const lacksModel = (view) => view?.audience === "owner" && !view.connected

/** Whether the start of the empty lab stands before all that needs a model. */
export const startsWithSetup = () =>
  setup.view ? showsSetup(setup.view) || lacksModel(setup.view) : !wasFine()
