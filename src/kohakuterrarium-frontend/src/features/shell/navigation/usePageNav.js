import { onBeforeUnmount, watch } from "vue"

import { addressOf } from "@/features/shell/places/placeAddress"
import { currentPages, savedPages, setPages } from "@/platform/navigation/touchHistory"

/**
 * Keep the browser's Back in step with the pages of the shell on screen, until it is left.
 * `shown()` is the id of the page shown, or nothing while none is, and `open()` changes with the
 * pages that are open. `restore(saved, id)` makes the pages behind `id` after a load and
 * `next(pages, id)` those once it is shown; `how` is what `setPages` asks for.
 */
export function usePageNav({ shown, open, restore, next, how: ways }) {
  const how = { ...ways, address: addressOf }
  watch(
    [shown, open],
    ([id]) => {
      if (!id) return
      const pages = currentPages()
      const now = pages ? next(pages, id) : restore(savedPages(), id)
      if (String(now) !== String(pages)) setPages(now, how)
    },
    { immediate: true },
  )
  onBeforeUnmount(() => setPages(null, null))
}
