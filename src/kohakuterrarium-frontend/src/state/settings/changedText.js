/** What a manager changed in the settings, in the words the page has for it. */

import { LOCALE_DISPLAY_NAMES } from "@/platform/i18n/locale"
import "@/platform/i18n/gemsTexts"
import "@/platform/i18n/settingsTexts"

// `group.value` as `kt_set` names them. What is missing here is a name itself: a
// package, a plugin, a creature.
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
  "picture-model.model": "pictureModel.title",
  "picture-model.last_pictures": "pictureModel.last",
  "voice-model.model": "voiceModel.model",
  "voice.words": "voiceModel.words",
  "voice.read": "voiceModel.read",
  "voice.pause": "voiceModel.pause",
  "compaction-model.model": "compactModel.title",
  "compaction-model.when_idle": "compactIdle.title",
  "session-summary.source": "settings.sessionSummary.source",
  "session-summary.every_n_turns": "settings.sessionSummary.every",
  "session-summary.model": "settings.sessionSummary.model",
  "image-context.count": "settings.imageContext.title",
  "spawn.first": "settings.spawn.first",
  "spawn.ratio": "settings.spawn.ratio",
  "attention.mode": "attention.mode",
  "attention.quiet_seconds": "attention.quiet_seconds",
  "attention.messages": "attention.messages",
  "attention.pause_seconds": "attention.pause_seconds",
  "attention.active_turns": "attention.active_turns",
  "approvals.ask": "behaviour.ask",
  "logs.keep_days": "settings.logs.keep",
  "downloads.kind": "settings.downloads.kind",
  "downloads.own": "settings.downloads.own",
  "open-file.tell": "settings.workspace.openFile",
  "pictures.shown": "looks.title",
  "pictures.faces": "looks.faces",
  "pictures.size": "looks.size",
  "pictures.moves": "looks.moves",
  "node.process": "settings.node.title",
  "updates.at_start": "software.mode.title",
  "updates.channel": "software.channel.title",
  "updates.stay_on": "software.pin.title",
  "updates.source": "software.source.title",
  "computer-places.browser": "browser.open",
  "computer-places.places": "computer.places.title",
  "computer-places.network": "computer.new.network",
  "computer-places.project_folder": "computer.new.project_folder",
  "gems.name": "gems.setup.name",
  "gems.purpose": "gems.setup.purpose",
  "gems.model": "gems.setup.model",
  "gems.looks_after": "gems.setup.attention",
  "gems.creature": "gems.setup.creature",
  "gems.rhythm": "gems.setup.rhythm",
  "gems.slots": "gems.setup.times",
  "gems.wakes_on": "gems.setup.happens",
  "gems.own_ideas": "gems.setup.ideas",
  "gems.browser": "gems.setup.browser",
  "gems.computer": "gems.setup.computer",
  "gems.compact_at": "gems.setup.length",
  "gems.stickers": "stickers.gems",
  "gems.remembers": "gems.setup.remembers",
  "tray.tray": "settings.desktop.trayTitle",
  "tray.start_at_login": "settings.desktop.autostartTitle",
  "tray.start_hidden": "settings.desktop.startHiddenTitle",
  "tray.shortcut": "settings.desktop.summonTitle",
  "tray.keep_awake": "settings.desktop.keepAwakeTitle",
  "tray.reopen_windows": "settings.desktop.restoreTitle",
  "tray.answer_from_notifications": "settings.desktop.notifyActionsTitle",
  "tray.window_material": "settings.desktop.materialTitle",
  "tray.explorer_menu": "settings.desktop.explorerTitle",
  "at-login.start_at_login": "settings.desktop.autostartTitle",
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
  "pictures.size": {
    none: "looks.size.none",
    small: "looks.size.small",
    medium: "looks.size.medium",
    large: "looks.size.large",
  },
  "session-summary.source": {
    llm: "settings.sessionSummary.source.llm",
    compaction: "settings.sessionSummary.source.compaction",
    heuristic: "settings.sessionSummary.source.heuristic",
  },
  "gems.rhythm": {
    day: "gems.rhythm.day",
    patrol: "gems.rhythm.patrol",
    steady: "gems.rhythm.steady",
  },
  "gems.own_ideas": {
    branch: "gems.setup.ideas.branch",
    in_place: "gems.setup.ideas.in_place",
  },
  "attention.mode": {
    addressed: "attention.mode.addressed",
    everyone: "attention.mode.everyone",
    named: "attention.mode.named",
  },
  "node.process": { same: "settings.node.same", separate: "settings.node.separate" },
  "updates.at_start": {
    manual: "software.mode.manual",
    "notify-on-launch": "software.mode.notify-on-launch",
    "auto-on-launch": "software.mode.auto-on-launch",
  },
  "updates.channel": {
    stable: "software.channel.stable",
    beta: "software.channel.beta",
    nightly: "software.channel.nightly",
  },
  "tray.keep_awake": {
    never: "settings.desktop.keepAwakeNever",
    running: "settings.desktop.keepAwakeRunning",
    "running-on-ac": "settings.desktop.keepAwakeAc",
  },
  "tray.window_material": {
    none: "settings.desktop.material.none",
    auto: "settings.desktop.material.auto",
    mica: "settings.desktop.material.mica",
    acrylic: "settings.desktop.material.acrylic",
  },
}

/** The title of a group, before labels that say too little without it. */
const TITLES = {
  logs: "settings.logs.title",
  spawn: "settings.spawn.title",
  attention: "attention.title",
  "session-summary": "settings.sessionSummary.title",
  "computer-places": "computer.places.title",
}

function valueText(id, value, t) {
  if (id === "look.language") return LOCALE_DISPLAY_NAMES[value] || value
  const key = VALUES_OF[id]?.[value] || VALUES[value]
  return key ? t(key) : value
}

/** Whose value it is and which: `Ruby slots` of a Gem is `["Ruby", "slots"]`. */
function ownerAndKey(setting, name, t) {
  const at = setting === "gems" ? name.lastIndexOf(" ") : -1
  if (at >= 0) return [name.slice(0, at), name.slice(at + 1)]
  return [TITLES[setting] ? t(TITLES[setting]) : "", name]
}

/** One `set` entry of a diary or a timeline, `label: old → new` for each value. */
export function changedText(entry, t) {
  if (!entry.changes) return entry.text
  return entry.changes
    .map(({ name, was, now }) => {
      const [owner, key] = ownerAndKey(entry.setting, name, t)
      const id = `${entry.setting}.${key}`
      const own = LABELS[id] ? t(LABELS[id]) : name
      const label = LABELS[id] ? [...new Set([owner, own])].filter(Boolean).join(" · ") : name
      return t("common.fact", {
        label,
        value: `${valueText(id, was, t)} → ${valueText(id, now, t)}`,
      })
    })
    .join(t("settings.changed.join"))
}
