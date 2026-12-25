/** Gives the cards of changed files their undo in a session. */

import { provideChangeHost } from "@/features/chat/tools/change/changeHost"
import { useEditorStore } from "@/features/editor/store/editor"
import { creaturePlace } from "@/features/session/model/files/reference/creaturePlace"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { fullPath, pathBelow } from "@/features/session/model/files/paths"

/** A function that gives the change host of a creature; see `chat/tools/change/changeHost.js`. */
export function useUndoHosts() {
  const ctx = useSessionV2()
  const { undo } = ctx
  const editor = useEditorStore()
  return (who) => {
    const pwd = () => creaturePlace(ctx, who()).pwd
    return {
      pwd,
      shortPath: (path) => pathBelow(pwd(), fullPath("", path)),
      able: () => undo.runs(),
      follow: () => undo.follow(who()),
      isUndone: (change, n) => undo.isUndone(who(), change, n),
      run: (items, options) => undo.run(who(), items, { ...options, editor }),
    }
  }
}

/** Undo for the cards below the calling component, of what the creature `who()` changed. */
export function provideChanges(who) {
  provideChangeHost(useUndoHosts()(who))
}
