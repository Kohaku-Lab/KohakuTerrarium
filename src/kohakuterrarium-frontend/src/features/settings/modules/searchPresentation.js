export function webSearchPresentation(values, t) {
  const text = (key) => t(`settings.search.${key}`)
  const backend = values.backend || "duckduckgo"
  return {
    spacious: true,
    advancedLabel: text("advanced"),
    availabilityLabel: text("availability"),
    unavailable: text("unavailable"),
    autoSave: text("autoSave"),
    saving: text("saving"),
    saved: text("saved"),
    fields: {
      backend: {
        wide: true,
        availability: true,
        hint: ["duckduckgo", "codex", "deepseek", "deepseek_api"].includes(backend)
          ? text(`hint.${backend}`)
          : "",
      },
      codex_model: { visible: backend === "codex", wide: true },
      deepseek_model: { visible: backend === "deepseek", wide: true },
      need_content: { visible: backend === "deepseek_api", wide: true },
      localization: { visible: backend === "deepseek_api", advanced: true, wide: true },
      fallback: { advanced: true, wide: true },
    },
  }
}
