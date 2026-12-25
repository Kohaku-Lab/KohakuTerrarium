/**
 * What waits for the user in the session of `ctx`: every question, and those of
 * one creature by name.
 */

import { computed } from "vue"

import { asksOf } from "@/features/shell/waiting/asks"
import { creaturesOf } from "@/features/shell/waiting/shownWho"
import { useWaiting } from "@/features/shell/waiting/useWaiting"

export function useSessionWaits(ctx) {
  const waiting = useWaiting()
  const asks = computed(() =>
    asksOf(waiting.items.value, ctx.sessionId.value, ctx.instanceId.value),
  )
  return { asks, asksBy: (name) => asks.value.filter((ask) => creaturesOf(ask).includes(name)) }
}
