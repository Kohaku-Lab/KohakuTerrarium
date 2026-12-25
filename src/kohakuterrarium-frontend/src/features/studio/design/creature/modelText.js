/** What a creature thinks with, in words. `models` is null until the catalog is there. */
export function modelText({ config, effective, models, t }) {
  const controller = config.controller || {}
  const chosen = controller.llm || config.llm_profile || controller.model || effective?.model || ""
  const effort = effective?.reasoning_effort ? ` · ${effective.reasoning_effort}` : ""
  if (chosen) {
    const row = (models || []).find((one) =>
      [one.name, `${one.provider}/${one.name}`].includes(chosen),
    )
    return `${row?.name || chosen}${effort}`
  }
  if (!models) return "…"
  const usual = models.find((one) => one.is_default)
  if (usual) return `${usual.name}${effort}`
  const any = models.some((one) => one.available)
  return `${t(any ? "raise.thinks.usual" : "design.mind.none")}${any ? effort : ""}`
}
