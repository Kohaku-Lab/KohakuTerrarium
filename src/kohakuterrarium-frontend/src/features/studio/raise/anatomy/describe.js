/**
 * What a creature is made of, told in words: seven parts, each with `lead` (what
 * it comes down to), `lines` of `{ label, text, note }` and `from`, what it
 * descends from. A part that has neither says `empty`. For a comparison a line has the
 * `items` of its list or the `whole` text, and `fromFile` when it is the start of a
 * prompt that is a file (`leadFromFile` for the lead).
 */

import { groupName, inARow, moduleEntries } from "@/features/settings/modules/moduleEntries"
import { habitText } from "@/features/studio/creature/habits"
import { listText } from "@/platform/i18n/listText"

import { daysText } from "@/platform/time/dayNames"

import { daysOf, timeOf } from "./schedule"

export const PARTS = Object.freeze([
  { id: "who", icon: "i-carbon-user-avatar" },
  { id: "thinks", icon: "i-carbon-idea" },
  { id: "does", icon: "i-carbon-tool-kit" },
  { id: "wakes", icon: "i-carbon-alarm" },
  { id: "remembers", icon: "i-carbon-notebook" },
  { id: "habits", icon: "i-carbon-plug" },
  { id: "team", icon: "i-carbon-network-4" },
])

const EXCERPT = 260
const SHOWN = 8

/** The last part of a reference: `@kt-biome/creatures/general` is `general`. */
export const baseName = (ref) =>
  String(ref || "")
    .split(/[\\/]/)
    .filter(Boolean)
    .at(-1) || ""

/** The first sentences of a prompt, without its headings and markup. */
export function excerpt(prompt, longest = EXCERPT) {
  const said = String(prompt || "")
    .replace(/```[\s\S]*?(```|$)/g, "")
    .replace(/<!--[\s\S]*?-->|\{%[\s\S]*?%\}|\{\{[\s\S]*?\}\}/g, "")
    .split("\n")
    .filter((line) => !/^\s*(#|---|===)/.test(line))
    .join("\n")
    .replace(/^\s*[-*]\s+/gm, "")
    .replace(/[*_`]{1,2}(\S[^*_`]*)[*_`]{1,2}/g, "$1")
    .replace(/\s+/g, " ")
    .trim()
  if (said.length <= longest) return said
  const cut = said.slice(0, longest)
  return `${cut.replace(/\s+\S*$/, "")}…`
}

/** `seconds` as "every 5 minutes" in `t`'s language: the largest unit that fits evenly. */
export function everyText(seconds, t) {
  const s = Number(seconds)
  if (!(s > 0)) return ""
  const [unit, size] = [
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
    ["second", 1],
  ].find(([, one]) => s >= one && s % one === 0) || ["second", 1]
  const n = s / size
  return n === 1 ? t(`raise.every.${unit}`) : t(`raise.every.${unit}s`, { n })
}

/** When a timer or a schedule fires, in words. */
export function timeText(trigger, t) {
  if (trigger.interval != null || trigger.type === "timer")
    return everyText(trigger.interval ?? 60, t)
  const { key, value } = timeOf(trigger)
  const days = daysText(daysOf(trigger), t)
  if (key === "daily_at")
    return days ? t("raise.at.daysAt", { days, time: value }) : t("raise.at.daily", { time: value })
  const every =
    key === "every_minutes" ? everyText(value * 60, t) : t("raise.at.hourly", { n: value })
  return days ? t("raise.at.daysEvery", { days, every }) : every
}

function names(list, t) {
  const known = list.filter(Boolean)
  const more = known.length - SHOWN
  if (more <= 1) return listText(known)
  return t("raise.does.more", { names: known.slice(0, SHOWN).join(", "), n: more })
}

const plain = (text) =>
  String(text || "")
    .replace(/\r\n/g, "\n")
    .trim()

const nameIn = (prompt, name) =>
  String(prompt || "").replace(/\{\{-?\s*agent_name\s*-?\}\}/g, () => name || "")

function who({ config, prompt, effective, described, t }) {
  const description = (config.description || described || "").trim()
  const unwritten = plain(prompt) === plain(effective.unwritten_prompt)
  const said = unwritten ? "" : excerpt(nameIn(prompt, config.name))
  const fromFile = !config.system_prompt
  const line = { text: said, ...(fromFile ? { fromFile } : { whole: plain(prompt) }) }
  return {
    lead: description || said,
    leadFromFile: !description && fromFile,
    lines: description && said && said !== description ? [line] : [],
    from: config.base_config ? t("raise.descends", { name: baseName(config.base_config) }) : "",
  }
}

function thinks({ config, effective, models, t }) {
  const controller = config.controller || {}
  const chosen = controller.llm || config.llm_profile || effective.model || ""
  const effort = effective.reasoning_effort || ""
  const usual = models.find((one) => one.is_default)
  const label = chosen
    ? models.find((one) => [one.name, `${one.provider}/${one.name}`].includes(chosen))?.name ||
      chosen
    : usual
      ? t("raise.thinks.usualIs", { name: usual.name })
      : t("raise.thinks.usual")
  return { lead: label, lines: effort ? [{ text: t("raise.thinks.effort", { effort }) }] : [] }
}

function does({ effective, own, t }) {
  const wakers = new Set(effective.wakers || [])
  const listed = effective.tools || []
  const written = effective.own_tools || []
  const custom = new Set(written.map((one) => one.name))
  const tools = listed.filter((name) => !wakers.has(name) && !custom.has(name))
  const helpers = effective.subagents || []
  const servers = effective.mcp_servers || []
  return {
    lines: [
      ...written.map(({ name, description }) => ({
        label: name,
        own: true,
        text:
          description || own.find((one) => one.name === name)?.description || t("raise.does.own"),
      })),
      tools.length && { label: t("raise.does.tools"), text: names(tools, t), items: tools },
      helpers.length && {
        label: t("raise.does.helpers"),
        text: names(helpers, t),
        items: helpers,
      },
      servers.length && {
        label: t("raise.does.servers"),
        text: names(servers, t),
        items: servers,
      },
    ].filter(Boolean),
    empty: t("raise.does.none"),
  }
}

function waking(trigger, t) {
  const kind =
    trigger.type === "timer" || trigger.type === "schedule"
      ? timeText(trigger, t)
      : trigger.type === "channel"
        ? t("raise.wakes.channel", { name: trigger.channel })
        : trigger.name || trigger.type
  return { label: kind, text: trigger.prompt }
}

function wakes({ effective, t }) {
  const itself = {
    add_timer: "raise.wakes.setsTimer",
    add_schedule: "raise.wakes.setsSchedule",
    watch_channel: "raise.wakes.watches",
  }
  const sets = (effective.wakers || []).map((name) => (itself[name] ? t(itself[name]) : name))
  return {
    lead: t("raise.wakes.written"),
    lines: [
      ...(effective.triggers || []).map((one) => waking(one, t)),
      ...sets.map((text) => ({ text })),
    ],
  }
}

function remembers({ effective, t }) {
  return {
    lines: [
      effective.remembers !== false && { text: t("raise.remembers.memory") },
      effective.compacts !== false && { text: t("raise.remembers.compacts") },
      (effective.tools || []).includes("search_history") && { text: t("raise.remembers.history") },
    ].filter(Boolean),
    empty: t("raise.remembers.nothing"),
  }
}

function habits({ effective, pluginOf, t }) {
  const options = effective.plugin_options || {}
  // what the creature's own config names is told in any case
  const plugins = (effective.plugins || [])
    .filter(Boolean)
    .map((name) => ({ type: "plugin", name, ...pluginOf(name), listed: true }))
  const lines = moduleEntries(plugins).map(({ group, modules }) => {
    const text = inARow(modules.map(({ name }) => habitText(pluginOf(name), options[name], t)))
    if (group) return { label: groupName(group, t), text }
    return text ? { text } : { label: modules[0].name, text: "" }
  })
  return { lines, empty: t("raise.habits.none") }
}

function team({ teams, path, t }) {
  const those = teams.filter((one) => (one.of_creatures || []).includes(path))
  return {
    lines: those.map((one) => ({
      team: one,
      label: one.name,
      text: listText(one.members || []),
    })),
    empty: t("raise.team.alone"),
  }
}

const TELL = { who, thinks, does, wakes, remembers, habits, team }

/**
 * Every part in words. `facts`: the `path` of the creature, its `config` and `prompt`,
 * what it comes to (`effective`, see `withDraft`), the `models` and `teams` there
 * are, its folder's `own` tools, `pluginOf(name)`, `t`, and `described`, what the package
 * says of it when its config says nothing.
 */
export function describe(facts) {
  const known = { teams: [], own: [], models: [], pluginOf: () => null, ...facts }
  known.config = facts.config || {}
  known.effective = facts.effective || {}
  return PARTS.map(({ id, icon }) => {
    const told = { lead: "", lines: [], from: "", empty: "", ...TELL[id](known) }
    if (!told.empty) told.empty = known.t(`raise.${id}.none`)
    return { id, icon, title: known.t(`raise.part.${id}`), ...told }
  })
}
