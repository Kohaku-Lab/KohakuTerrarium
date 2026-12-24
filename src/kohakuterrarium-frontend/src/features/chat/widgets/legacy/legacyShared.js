/**
 * Helpers shared by the built-in legacy renderers (card, ask_text, confirm,
 * selection, progress, notification): resolution state and style maps.
 */

import { computed } from "vue"

import "./legacy.css"
import { approvalOf, confirmWords, promptSummary } from "@/features/shell/waiting/approval"
import { useI18n } from "@/platform/i18n/i18n"

/** The label of the option with this id, or the id when no option has it. */
export function optionLabel(options, id) {
  const option = (options || []).find((o) => o.id === id)
  return option?.label || String(id ?? "")
}

/** What was answered to a confirm prompt, by whom when it was not the user, and whether it is yet to be sent. */
export function answerLine(widget, t) {
  const { repliedActionId, repliedBy, waits } = widget.resolution || {}
  const answer = optionLabel(confirmWords(widget.spec, t).options, repliedActionId)
  return [answer, repliedBy, waits && t("chat.awaitsLink")].filter(Boolean).join(" · ")
}

/** How an interaction ended, or what it waits for, in words; "" while it can be answered. */
function endingLabel(resolution, t) {
  if (resolution.waits) return t("chat.awaitsLink")
  if (resolution.timedOut) return t("interaction.timedOut")
  if (resolution.cancelled || resolution.repliedActionId === "cancel")
    return t("interaction.cancelled")
  if (resolution.superseded) return t("interaction.answeredElsewhere")
  if (resolution.replied) return t("interaction.answered")
  return resolution.awayAt ? t("interaction.whenBack", { machine: resolution.awayAt }) : ""
}

/** How an approval ended: the answer and who gave it, or why there is none. */
export function decisionLine(widget, t) {
  const resolution = widget.resolution || {}
  return resolution.repliedActionId ? answerLine(widget, t) : endingLabel(resolution, t)
}

/** The one line an approval leaves behind, `{ icon, name, text, ending }`; null for anything else. */
function foldedApproval(widget, t) {
  const message = { uiEventType: "confirm", payload: widget.spec }
  const approval = approvalOf(message)
  const resolution = widget.resolution || {}
  const ending = endingLabel(resolution, t)
  if (!approval || !ending) return null
  const answered = resolution.repliedActionId
  const denied = answered === approval.deny
  return {
    icon:
      !answered || resolution.waits
        ? "i-carbon-time"
        : denied
          ? "i-carbon-close text-coral"
          : "i-carbon-checkmark text-sage",
    name: approval.subagent ? `${approval.tool} (${approval.subagent})` : approval.tool,
    text: promptSummary(message),
    ending: answered ? `→ ${answerLine(widget, t)}` : ending,
  }
}

/** Reactive resolution flags of a legacy widget (answered / elsewhere / timed out / cancelled) and the answer given. */
export function useResolution(props) {
  const { t } = useI18n()
  const resolution = computed(() => props.widget.resolution || {})
  const isResolved = computed(
    () =>
      resolution.value.replied === true ||
      resolution.value.superseded === true ||
      resolution.value.timedOut === true ||
      resolution.value.cancelled === true ||
      !!resolution.value.awayAt,
  )
  const resolvedLabel = computed(() => endingLabel(resolution.value, t))
  const repliedActionId = computed(() => resolution.value.repliedActionId || "")
  const repliedValues = computed(() => resolution.value.repliedValues || null)
  return { isResolved, resolvedLabel, repliedActionId, repliedValues }
}

export function confirmButtonType(style) {
  if (style === "primary") return "primary"
  if (style === "danger") return "danger"
  return ""
}

export function notificationIconClass(level) {
  return (
    {
      info: "i-carbon-information text-iolite",
      success: "i-carbon-checkmark-filled text-sage",
      warning: "i-carbon-warning-alt text-amber",
      error: "i-carbon-error-filled text-coral",
    }[level || "info"] || "i-carbon-information text-iolite"
  )
}

export function progressPercent(spec) {
  const v = spec?.value
  const m = spec?.max
  if (v == null || !m) return null
  return Math.max(0, Math.min(100, Math.round((v * 100) / m)))
}

/** Minimized-chrome icon and one-line summary ``(widget, t)`` for each legacy renderer id; `folded` is the line that stands for a finished one. */
export const LEGACY_CHROME = {
  "kt.ask_text": {
    icon: () => "i-carbon-chat text-iolite",
    summary: (w, t) => w.spec?.prompt || t("chat.widget.inputRequested"),
  },
  "kt.confirm": {
    icon: () => "i-carbon-warning-alt text-amber",
    summary: (w, t) => confirmWords(w.spec, t).prompt || t("chat.widget.confirm"),
    folded: foldedApproval,
  },
  "kt.selection": {
    icon: () => "i-carbon-list-checked text-iolite",
    summary: (w, t) => w.spec?.prompt || t("chat.widget.selection"),
  },
  "kt.progress": {
    icon: (w) => (w.spec?.complete ? "i-carbon-checkmark text-sage" : "i-carbon-time text-iolite"),
    summary: (w, t) => w.spec?.label || t("chat.widget.progress"),
  },
  "kt.notification": {
    icon: (w) => notificationIconClass(w.spec?.level),
    summary: (w) => w.spec?.text || "",
  },
  "kt.card": {
    icon: () => "i-carbon-document text-warm-500",
    summary: (w, t) => w.spec?.title || t("chat.widget.card"),
  },
}
