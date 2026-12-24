import { onBeforeUnmount } from "vue"

import { watchKind } from "@/platform/ws/serverChanges/feed"

/**
 * Call `reload` when one of `kinds` changed on the server, whoever changed it, and when
 * changes may have gone unseen. The component reads its values itself at first. `settings`
 * are those of the whole KT, `packages` the installed ones.
 */
export function useServerChanged(kinds, reload) {
  const stops = kinds.map((kind) => {
    let missed = false
    return watchKind(kind, {
      watching(same) {
        if (missed && !same) reload()
        missed = false
      },
      changed: () => reload(),
      down: () => (missed = true),
    })
  })
  onBeforeUnmount(() => stops.forEach((stop) => stop()))
}
