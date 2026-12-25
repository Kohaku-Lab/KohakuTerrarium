/** When channel messages are read: the settings of KT, of a channel and of one member of it. */

import { onMounted, ref } from "vue"

import { optionsFor } from "@/features/graph/model/data/spawn"
import { settingsAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

export const MODES = ["addressed", "everyone", "named"]
/** What a rule says that says nothing itself. */
export const AS_ABOVE = ""
const DEFAULTS = {
  mode: "addressed",
  quiet_seconds: 60,
  messages: 10,
  pause_seconds: 180,
  active_turns: 3,
}
const OFFERED = {
  quiet_seconds: [10, 30, 60, 120, 300, 900],
  messages: [3, 5, 10, 20, 50],
  pause_seconds: [0, 60, 180, 600, 1800],
  active_turns: [0, 1, 3, 5, 10],
}

/** The numbers of a rule with what can be chosen for each, the current value among them. */
export const numbersOf = (rule) =>
  Object.entries(OFFERED).map(([key, offered]) => ({
    key,
    value: rule[key] === undefined ? AS_ABOVE : String(rule[key]),
    options: optionsFor(offered, rule[key]),
  }))

/** What a channel says by itself, without what it says of single members. */
export function ruleOf(channel) {
  const { members: _members, changed_at: _changed, ...rule } = channel?.attention || {}
  return rule
}

/** What a channel says of one member, which it may name by its id or its name. */
export function apartOf(channel, member) {
  const members = channel?.attention?.members || {}
  return members[member.id] || members[member.name] || {}
}

/** The settings of the whole KT; the defaults until, or unless, a server says them. */
export function useAttentionOfAll() {
  const all = ref(DEFAULTS)
  async function load() {
    try {
      all.value = { ...DEFAULTS, ...(await settingsAPI.getAttention()) }
    } catch {
      /* An older server has no such settings. */
    }
  }
  onMounted(load)
  useServerChanged(["settings"], load)
  return all
}
