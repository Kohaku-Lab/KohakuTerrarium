/** The way from the calls and cards of a conversation of a live session to the screen beside it. */

import { BROWSER, provideScreenLink } from "@/features/chat/tools/screen/screenLink"
import { screensOf } from "@/features/session/model/sessionModel"
import { screenPath } from "@/features/session/side/screen/useScreenStream"
import { useAccessStore } from "@/platform/hosts/access"

/** The place that `creature` of `instance` means when it names none. */
export const firstDesk = (instance, creature) =>
  screensOf(instance).find((one) => one.creature === creature && one.place !== BROWSER)?.place || ""

/** `writer` gives the name of the creature whose conversation is below the calling component. */
export function provideSessionScreens(ctx, writer) {
  const access = useAccessStore()
  const session = () => ctx.sessionId.value
  const link = {
    open: (place, kept = null, creature = writer()) =>
      ctx.openSide("screen", { creature, place, kept }),
    pathOf: (place, creature = writer()) =>
      access.isOpen("screen") ? screenPath(session(), creature, place) : "",
    named: (place, creature = writer()) => place || firstDesk(ctx.instance.value, creature),
  }
  provideScreenLink(link)
  return link
}
