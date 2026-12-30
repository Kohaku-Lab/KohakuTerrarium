import { computed, inject } from "vue"

import { signsShown } from "@/design/format/signs"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import {
  refusalInResult,
  refusalTitle,
  saidInResult,
} from "@/features/chat/message/refused/refusal.js"
import { useChatStore } from "@/features/chat/store/chat"
import { exitCode, heldFor, plainEnd, waitsForTeam } from "@/features/chat/tools/callEnd.js"
import { toolName } from "@/features/chat/tools/chatToolGrouping.js"
import { useDecision } from "@/features/chat/tools/decisions"
import { saidError } from "@/features/chat/tools/saidErrors.js"
import { toolArgPieces } from "@/features/chat/tools/toolArgs.js"
import { useI18n } from "@/platform/i18n/i18n"

/** As much of its arguments as is said with the name of a call. */
const SAID_ARGS = 120

/** How the call of `call()` stands, in signs and in the words of the page. */
export function useCallState(call) {
  const chat = inject("chatStore", null) || useChatStore()
  // The conversation this call belongs to; the active one where no message row says.
  const messageTab = inject("messageTab", null)
  const pearlHost = usePearlHost()
  const { t } = useI18n()

  const isAgent = computed(() => call().kind === "subagent")
  const failed = computed(() => call().status === "error")
  const name = computed(() => toolName(call().name))
  const argPieces = computed(() => toolArgPieces(call(), { carded: Boolean(pearlHost) }))
  const decision = useDecision(() => call().jobId, t)

  // The machine of a running call went away: how the call goes on is not known here.
  const awayAt = computed(() => chat.machineAwayAt(messageTab?.value || chat.activeTab))
  const away = computed(() => call().status === "running" && !!awayAt.value)
  const running = computed(() => call().status === "running" && !away.value)

  // Read again every second while the call runs: `getJobElapsed` follows the clock of the store.
  const elapsed = computed(() => {
    if (running.value) return chat.getJobElapsed(call())
    return call().duration ? `${call().duration.toFixed(1)}s` : ""
  })

  const ended = computed(() => {
    const { status, result, writtenBy } = call()
    const plain = ["error", "interrupted"].includes(status) ? plainEnd(result, writtenBy) : null
    return plain ? t(plain.key, plain.values) : ""
  })

  const refusedChild = computed(() =>
    isAgent.value && failed.value ? saidInResult(t, call().result) : "",
  )

  /** A tool call that a service or a server refused: `{refusal, rest}`. */
  const refusedCall = computed(() =>
    !isAgent.value && failed.value ? refusalInResult(call().result) : null,
  )

  /** What KT itself says of a failed call, in the words of the page. */
  const said = computed(() => {
    if (isAgent.value || !failed.value || ended.value || refusedCall.value) return ""
    const known = saidError(call().result, call().name)
    return known ? t(known.key, known.values) : ""
  })

  /** Why the call failed, in one line. */
  const failure = computed(() => {
    const { result } = call()
    if (refusedChild.value || !failed.value || ended.value || typeof result !== "string") return ""
    if (refusedCall.value) return refusalTitle(t, refusedCall.value.refusal)
    if (said.value) return said.value
    const code = exitCode(result)
    if (code !== null) return t("chat.call.exited", { code })
    return result
      .trim()
      .replace(/^(?:ERROR|Error): /, "")
      .split("\n", 1)[0]
  })

  /** Why the message this call sent has not arrived yet. */
  const held = computed(() => {
    const machines = heldFor(call())
    if (machines) return t("machine.sentWhileAway", { machines })
    return waitsForTeam(call()) ? t("machine.teamComes") : ""
  })

  const stateWords = computed(() => {
    if (away.value) return t("machine.awayShort")
    if (call().notStarted) return t("chat.call.notStarted")
    if (ended.value) return ended.value
    const known = { running: "running", error: "error", interrupted: "stopped" }
    return t(`common.status.${known[call().status] || "done"}`)
  })

  /** The line in words: what was called with what, and how it stands. */
  const heardAs = computed(() => {
    const called = `${t(isAgent.value ? "chat.call.subagent" : "chat.call.tool")} ${name.value}`
    const words = argPieces.value.map((piece) => piece.text).join("")
    const given = signsShown(words).slice(0, SAID_ARGS)
    const more = failure.value || decision.value || held.value
    return [called, stateWords.value, more, given].filter(Boolean).join(", ")
  })

  const statusIcon = computed(() => {
    const { status, notStarted } = call()
    if (away.value) return { icon: "\u25cb", class: "text-warm-500" }
    if (status === "running") return { icon: "\u2699", class: "text-amber kohaku-pulse" }
    if (notStarted || ended.value) return { icon: "\u25cb", class: "text-warm-500" }
    if (status === "error") return { icon: "\u2717", class: "text-coral" }
    if (status === "interrupted") return { icon: "\u25cb", class: "text-amber" }
    return { icon: "\u2713", class: "text-sage" }
  })

  return {
    ...{ name, argPieces, decision, awayAt, away, running, elapsed, ended, held },
    ...{ refusedChild, refusedCall, said, failure, heardAs, statusIcon },
  }
}
