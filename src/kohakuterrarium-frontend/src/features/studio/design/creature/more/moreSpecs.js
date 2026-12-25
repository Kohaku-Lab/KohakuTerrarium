/**
 * What of a creature is seldom changed, as `[{ id, specs }]`; a spec is one of
 * `optionSpecs.js` with `path`, where the config says it, and `short` for the closed line.
 */

const PROVIDERS = ["none", "auto", "model2vec", "sentence-transformer", "api"]
const LOCAL = ["model2vec", "sentence-transformer"]

const at = (config, path) => path.split(".").reduce((one, key) => one?.[key], config)

/** `presets` are the models for searching by meaning that KT knows, by provider. */
export function moreSpecs({ config, compacts, presets, t }) {
  const spec = (id, path, kind, more = {}) => ({
    key: id,
    path,
    kind,
    label: t(`more.${id}.label`),
    short: t(`more.${id}.short`),
    about: "",
    default: null,
    ...more,
  })
  const choices = (id, values) =>
    values.map((value) => ({ value, label: t(`more.${id}.${value}`), why: "" }))

  const on = valueOf(config, { path: "compact.enabled" }) ?? compacts ?? true
  const provider = at(config, "history.embedding.provider") || ""
  const known = Object.keys(presets?.[provider] || {}).map((key) => `@${key}`)
  return [
    {
      id: "compact",
      specs: [
        spec("model", "compact.compact_model", "model", { about: t("compactModel.hint") }),
        spec("enabled", "compact.enabled", "switch", { default: compacts ?? true }),
        ...(on
          ? [
              spec("threshold", "compact.threshold", "number", { default: 0.8, min: 0, max: 1 }),
              spec("atMost", "compact.at_most", "number", { min: 0 }),
              spec("target", "compact.target", "number", { default: 0.5, min: 0, max: 1 }),
              spec("keep", "compact.keep_recent_turns", "number", { default: 8, min: 0 }),
              spec("idle", "compact.when_idle", "number", {
                min: 0,
                about: t("compactIdle.creatureHint"),
              }),
              spec("window", "compact.max_tokens", "number", {
                min: 0,
                about: t("more.window.about"),
              }),
            ]
          : []),
      ],
    },
    {
      id: "history",
      specs: [
        spec("provider", "history.embedding.provider", "choice", {
          default: "none",
          choices: choices("provider", PROVIDERS),
        }),
        ...(provider && provider !== "none" && provider !== "auto"
          ? [
              spec("searchModel", "history.embedding.model", "text", {
                about: t(
                  LOCAL.includes(provider) ? "more.searchModel.local" : "more.searchModel.api",
                ),
                suggestions: known,
              }),
            ]
          : []),
        ...(provider === "sentence-transformer"
          ? [
              spec("device", "history.embedding.device", "choice", {
                default: "cpu",
                choices: choices("device", ["cpu", "cuda"]),
              }),
            ]
          : []),
        ...(provider === "sentence-transformer" || provider === "api"
          ? [
              spec("dimensions", "history.embedding.dimensions", "number", {
                min: 1,
                about: t("more.dimensions.about"),
              }),
            ]
          : []),
      ],
    },
    {
      id: "engine",
      specs: [
        spec("format", "controller.tool_format", "choice", {
          default: "native",
          choices: ["native", "bracket", "xml"].map((value) => ({ value, label: value, why: "" })),
          about: t("more.format.about"),
        }),
        spec("messages", "controller.max_messages", "number", {
          default: 0,
          min: 0,
          about: t("more.messages.about"),
        }),
        spec("base", "base_config", "text", { about: t("more.base.about") }),
        spec("version", "version", "text", { default: "1.0", about: t("more.version.about") }),
      ],
    },
  ]
}

/** The places the config may say it at: settings of the model call also stand at its top. */
const placesOf = ({ path }) =>
  path.startsWith("controller.") ? [path, path.replace("controller.", "")] : [path]

/** What the config itself says of it, else undefined. */
export function valueOf(config, spec) {
  if (spec.path === "compact.enabled" && config.compact === false) return false
  const said = placesOf(spec)
    .map((path) => at(config, path))
    .find((one) => one !== undefined && one !== null)
  return typeof said === "object" ? JSON.stringify(said) : said
}

/** Write it with `patch(path, value)`; undefined takes it out of the config. */
export function putValue(config, spec, value, patch) {
  if (spec.path === "compact.enabled") {
    if (config.compact === false) return patch("compact", value ? undefined : false)
    if (value === spec.default && !config.base_config) value = undefined
  }
  const [first, ...others] = placesOf(spec)
  for (const path of others) if (at(config, path) !== undefined) patch(path, undefined)
  patch(first, value)
}

/** Whether the creature says something else here than one that says nothing. */
export function differs(config, spec) {
  const own = valueOf(config, spec)
  if (own === undefined || own === "") return false
  return !!config.base_config || own !== spec.default
}
