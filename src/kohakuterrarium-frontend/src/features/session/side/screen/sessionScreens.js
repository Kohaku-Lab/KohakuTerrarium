/** The way from the calls and cards of a conversation of a live session to the screen beside it. */

import { savedPicture } from "@/features/canvas/store/pearlsApi"
import { BROWSER, provideScreenLink } from "@/features/chat/tools/screen/screenLink"
import { screensOf } from "@/features/session/model/sessionModel"
import { screenPath } from "@/features/session/side/screen/useScreenStream"
import { useAccessStore } from "@/platform/hosts/access"

/** `writer` gives the name of the creature whose conversation is below the calling component. */
export function provideSessionScreens(ctx, writer) {
  const access = useAccessStore()
  const session = () => ctx.sessionId.value
  const firstOf = (creature) =>
    screensOf(ctx.instance.value).find((one) => one.creature === creature && one.place !== BROWSER)
      ?.place || ""
  const link = {
    open: (place, kept = null, creature = writer()) =>
      ctx.openSide("screen", { creature, place, kept }),
    pathOf: (place, creature = writer()) =>
      access.isOpen("screen") ? screenPath(session(), creature, place) : "",
    named: (place, creature = writer()) => place || firstOf(creature),
    fileOf: (path) => savedPicture({ session: session(), artifact: path }),
  }
  provideScreenLink(link)
  return link
}
