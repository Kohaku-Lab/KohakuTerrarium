/** What one turn changed, for the card at its end; `props` are its `messages`, `index` and `creature`, `host` knows what is taken back. */

import { computed } from "vue"

import { turnChanges } from "@/features/session/model/changes/changesOf"
import { creaturePlace } from "@/features/session/model/files/reference/creaturePlace"
import { useSessionV2 } from "@/features/session/model/sessionContext"

export function useTurnChanges(props, host) {
  const ctx = useSessionV2()
  const turn = computed(() => turnChanges(props.messages, props.index, host?.isUndone))
  // Oldest first, as they are made again; the files lie the other way round.
  const items = computed(() => [...turn.value.files].reverse().flatMap((file) => file.items))
  const counts = computed(() =>
    turn.value.files.reduce(
      (sum, { counts: { added, removed } }) => ({
        added: sum.added + added,
        removed: sum.removed + removed,
      }),
      { added: 0, removed: 0 },
    ),
  )
  const pwd = computed(() => creaturePlace(ctx, props.creature).pwd)
  return { turn, items, counts, pwd }
}
