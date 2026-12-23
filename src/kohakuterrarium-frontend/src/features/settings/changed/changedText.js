/** What a manager changed in the settings, in the words the page has for it. */

import { LOCALE_DISPLAY_NAMES } from "@/platform/i18n/locale"
import "@/platform/i18n/settingsTexts"

// `group.value` as `kt_set` names them. What is missing here is a name itself: a
// package, a plugin, an MCP server.
export const LABELS = {
  "look.theme": "common.theme",
  "look.language": "common.language",
  "display.zoom": "settings.prefs.desktopZoom",
  "display.phone_zoom": "settings.prefs.mobileZoom",
  "display.text_size": "settings.prefs.readingSize",
  "notifications.notifications": "settings.prefs.systemNotifications",
  "notifications.notify_waiting": "settings.prefs.notifyWaiting",
  "notifications.notify_done": "settings.prefs.notifyCompletion",
  "notifications.notify_words": "settings.prefs.notificationPreview",
  "notifications.sound": "settings.prefs.attentionSound",
  "notifications.sound_waiting": "settings.prefs.soundWaiting",
  "notifications.sound_done": "settings.prefs.soundCompletion",
  "notifications.title": "settings.prefs.dynamicTitle",
  "notifications.badge_done": "settings.prefs.completionBadge",
  "notifications.badge_waiting": "settings.prefs.inputRequiredBadge",
  "notifications.badge_icon": "settings.prefs.faviconBadge",
  "notifications.window": "settings.prefs.desktopAttention",
  "models.default": "settings.changed.defaultModel",
  "compaction-model.model": "compactModel.title",
  "session-summary.source": "settings.sessionSummary.source",
  "session-summary.every_n_turns": "settings.sessionSummary.every",
  "session-summary.model": "settings.sessionSummary.model",
  "image-context.count": "settings.imageContext.title",
  "spawn.first": "settings.spawn.first",
  "spawn.ratio": "settings.spawn.ratio",
  "approvals.ask": "settings.changed.approvals",
  "logs.keep_days": "settings.logs.keep",
}

const VALUES = {
  on: "settings.changed.on",
  off: "settings.changed.off",
  none: "settings.changed.none",
  "not there": "settings.changed.absent",
}

const VALUES_OF = {
  "look.theme": {
    dark: "common.dark",
    light: "common.light",
    system: "settings.changed.system",
  },
  "display.text_size": {
    default: "settings.prefs.readingSize.default",
    smaller: "settings.prefs.readingSize.smaller",
    larger: "settings.prefs.readingSize.larger",
  },
  "session-summary.source": {
    llm: "settings.sessionSummary.source.llm",
    compaction: "settings.sessionSummary.source.compaction",
    heuristic: "settings.sessionSummary.source.heuristic",
  },
}

function valueText(id, value, t) {
  if (id === "look.language") return LOCALE_DISPLAY_NAMES[value] || value
  const key = VALUES_OF[id]?.[value] || VALUES[value]
  return key ? t(key) : value
}

/** One `set` entry of a diary or a timeline, `label: old → new` for each value. */
export function changedText(entry, t) {
  if (!entry.changes) return entry.text
  return entry.changes
    .map(({ name, was, now }) => {
      const id = `${entry.setting}.${name}`
      const label = LABELS[id] ? t(LABELS[id]) : name
      return `${label}: ${valueText(id, was, t)} → ${valueText(id, now, t)}`
    })
    .join("; ")
}
