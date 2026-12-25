import { onScopeDispose, watch } from "vue"

import { watchKind } from "@/platform/ws/serverChanges/feed"

/**
 * Call `reload` when one of `kinds` changed on the server, whoever changed it, and when
 * changes may have gone unseen. Returns the function that stops it. `settings` are those of
 * the whole KT, `packages` the installed ones, `saved_sessions` what the lists tell of them.
 */
export function followKinds(kinds, reload) {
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
  return () => stops.forEach((stop) => stop())
}

/**
 * `followKinds` for as long as the component is there, which reads its values itself at first.
 * `kinds` is a function where they depend on what is shown, as `modulesKind` does; an empty
 * one is left out.
 */
export function useServerChanged(kinds, reload) {
  const now = typeof kinds === "function" ? kinds : () => kinds
  let stop = () => {}
  watch(
    () => now().filter(Boolean).join("\n"),
    (names) => {
      stop()
      stop = names ? followKinds(names.split("\n"), reload) : () => {}
    },
    { immediate: true },
  )
  onScopeDispose(() => stop())
}
