/**
 * What waits for the user in the session of `ctx`: every question, and those of
 * one creature by name.
 */

import { computed } from "vue"

import { asksOf } from "@/state/waiting/asks"
import { creaturesOf } from "@/state/waiting/shownWho"
import { useWaiting } from "@/features/waiting/useWaiting"

export function useSessionWaits(ctx) {
  const waiting = useWaiting()
  const asks = computed(() =>
    asksOf(waiting.items.value, ctx.sessionId.value, ctx.instanceId.value),
  )
  return { asks, asksBy: (name) => asks.value.filter((ask) => creaturesOf(ask).includes(name)) }
}
