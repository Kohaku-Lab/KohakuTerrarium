/**
 * What waits for the user in the session of `ctx`: `asks` are the questions somebody stands
 * still for, `asksBy(name)` those of one creature; `left` are the ones their creatures go on
 * without, `leftBy(name)` those of one creature, and `openBy(name)` all of one creature, those it stands still for first.
 * `markBy(name, state)` is the mark of a creature in `state`.
 */

import { computed } from "vue"

import { isPatient } from "@/features/questions/model"
import { asksOf, markOf } from "@/state/waiting/asks"
import { creaturesOf } from "@/state/waiting/shownWho"
import { useWaiting } from "@/features/waiting/useWaiting"

export function useSessionWaits(ctx) {
  const waiting = useWaiting()
  const here = (items) => asksOf(items, ctx.sessionId.value, ctx.instanceId.value)
  const asks = computed(() => here(waiting.items.value))
  // A drive that stopped has a place of its own.
  const left = computed(() => here(waiting.all.value).filter((ask) => isPatient(ask) && !ask.drive))
  const by = (items, name) => items.filter((ask) => creaturesOf(ask).includes(name))
  const asksBy = (name) => by(asks.value, name)
  const leftBy = (name) => by(left.value, name)
  return {
    asks,
    asksBy,
    left,
    leftBy,
    openBy: (name) => [...asksBy(name), ...leftBy(name)],
    markBy: (name, state) =>
      markOf(state, { waits: asksBy(name).length > 0, asked: leftBy(name).length > 0 }),
  }
}
