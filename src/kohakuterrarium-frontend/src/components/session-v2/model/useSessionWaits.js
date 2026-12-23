/**
 * What waits for the user in the session of `ctx`: every question, and those of
 * one creature by name. Nothing while its machine is away: no answer gets there.
 */

import { computed } from "vue"

import { asksOf } from "@/components/session-v2/touch/model/asks"
import { useWaiting } from "@/components/shell/touch/waiting/useWaiting"

export function useSessionWaits(ctx) {
  const waiting = useWaiting()
  const asks = computed(() =>
    ctx.instance.value?.status === "away"
      ? []
      : asksOf(waiting.items.value, ctx.sessionId.value, ctx.instanceId.value),
  )
  return { asks, asksBy: (name) => asks.value.filter((ask) => ask.who === name) }
}
