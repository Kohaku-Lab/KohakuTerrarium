import { presetKey, providerOf } from "@/features/settings/models/presetModel"
import { byFamily } from "@/features/models/inventory/modelOrder"
import { alsoOf } from "@/features/models/inventory/companies"
import { providerName, signsIn } from "@/features/models/inventory/providerName"

const bare = (text) =>
  String(text || "")
    .split("/")
    .at(-1)
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "")

/** Whether the provider's id of a model says more than its name. */
export const idDiffers = (model) => bare(model.model) !== bare(model.name)

/** The models of one provider: those in use, the user's own, the recommended ones, then the others. */
function ordered(models, inUse) {
  const rank = (model) => {
    if (inUse.has(presetKey(model))) return 0
    if (model.source === "user") return 1
    return model.front === false ? 3 : 2
  }
  return byFamily(models).sort((a, b) => rank(a) - rank(b))
}

/**
 * What the Models page lists, as `{ ready, locked, gone }`: the providers that can be used and
 * those that cannot yet, each `{ name, label, models, listed, package, newer, signIn }`, and the
 * models whose provider was deleted. `listed` says that the provider can be asked for its models,
 * `newer` what there is beyond its `package`. With a
 * `query` only what it finds stays; a provider found by its name keeps all its models.
 */
export function modelGroups(models, backends, { query = "", inUse = [] } = {}) {
  const needle = query.trim().toLowerCase()
  const used = new Set(inUse)
  const has = (...texts) => texts.join(" ").toLowerCase().includes(needle)
  const isNamed = ({ name, label }) => has(name, label, alsoOf(name))
  const groups = new Map(
    backends.map((backend) => [
      backend.name,
      {
        name: backend.name,
        label: providerName(backend.name, backend.built_in !== false, backend.title),
        ready: backend.available !== false,
        listed: Boolean(backend.model_discovery),
        package: backend.package || "",
        newer: backend.newer || null,
        signIn: signsIn(backend),
        models: [],
      },
    ]),
  )
  const gone = []
  for (const model of models) {
    const name = providerOf(model)
    if (model.provider_missing) {
      gone.push(model)
      continue
    }
    if (!groups.has(name))
      groups.set(name, {
        name,
        label: providerName(name, false, model.provider_title),
        ready: false,
        listed: false,
        models: [],
      })
    const group = groups.get(name)
    group.ready ||= model.available !== false
    group.models.push(model)
  }
  const found = [...groups.values()]
    .map((group) => ({
      ...group,
      models: ordered(
        group.models.filter((model) => isNamed(group) || has(model.name, model.model || "")),
        used,
      ),
    }))
    .filter((group) => !needle || group.models.length || isNamed(group))
    .sort((a, b) => a.label.localeCompare(b.label))
  return {
    ready: found.filter((group) => group.ready),
    locked: found.filter((group) => !group.ready),
    gone: gone.filter((model) => has(model.name, model.model || "", providerOf(model))),
  }
}
