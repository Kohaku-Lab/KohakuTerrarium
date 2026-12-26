/** Pure helpers of the Models section: which model a record is, whose it is, copies and display. */

import { optionLine, optionWords } from "@/features/models/named/optionWords"

/** `provider/name`, the identity of a preset. */
export function presetKey(preset) {
  if (!preset) return ""
  return `${preset.provider || preset.login_provider || ""}/${preset.name || ""}`
}

export const providerOf = (preset) => preset.provider || preset.login_provider || "unknown"

/** The identity in a selector `provider/name[@variations]`. */
export const keyOfSelector = (selector) => String(selector || "").split("@", 1)[0]

/** The options in a selector of `preset` as they are read: "Reasoning high · Context 400k". */
export function optionsText(selector, preset, t) {
  const options = String(selector || "").split("@")[1]
  const chosen = (options || "").split(",").map((option) => option.split("="))
  return optionLine(optionWords(Object.fromEntries(chosen.filter(([, value]) => value)), preset, t))
}

/** "changed" for a built-in model the user changed, "yours" for one they added, "" for the others. */
export function markOf(preset) {
  if (preset?.source !== "user") return ""
  return preset.built_in ? "changed" : "yours"
}

/** The model that came after this one, by its name; "" while KT recommends it or has no newer one. */
export const newerThan = (preset) =>
  String(preset?.successor || "")
    .split("/")
    .at(-1)

/** 128000 -> "128k", 1000000 -> "1M". */
export function formatCount(count) {
  if (!count) return ""
  if (count >= 1_000_000) return `${+(count / 1_000_000).toFixed(2)}M`
  if (count >= 1000) return `${Math.round(count / 1000)}k`
  return String(count)
}

/** `name` made unique among the provider's presets: `name-custom`, then `name-custom-2`, … */
export function freeName(name, provider, presets) {
  const taken = new Set(presets.filter((p) => providerOf(p) === provider).map((p) => p.name))
  let candidate = `${name}-custom`
  for (let n = 2; taken.has(candidate); n++) candidate = `${name}-custom-${n}`
  return candidate
}

/** An unsaved user preset copied from `base`, variation groups included. */
export function cloneOf(base, presets, provider = providerOf(base)) {
  const copy = JSON.parse(JSON.stringify(base))
  delete copy.effective_api_dialect
  return {
    ...copy,
    provider,
    name: freeName(base.name, provider, presets),
    source: "user",
    built_in: false,
    is_default: false,
  }
}
