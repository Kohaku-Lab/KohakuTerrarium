import { optionLine, optionWords } from "@/features/models/named/optionWords"
import { parseSelector } from "@/features/models/named/selector"

/** What a creature thinks with, in words. `models` is null until the catalog is there. */
export function modelText({ config, effective, models, t }) {
  const controller = config.controller || {}
  const chosen = controller.llm || config.llm_profile || controller.model || effective?.model || ""
  const effort = effective?.reasoning_effort ? ` · ${effective.reasoning_effort}` : ""
  if (chosen) {
    const [base] = chosen.split("@")
    const row = (models || []).find((one) =>
      [one.name, `${one.provider}/${one.name}`].includes(base),
    )
    const options = optionLine(optionWords(parseSelector(chosen).selections, row, t), true)
    return [`${row?.name || base}${effort}`, options].filter(Boolean).join(" · ")
  }
  if (!models) return "…"
  const usual = models.find((one) => one.is_default)
  if (usual) return `${usual.name}${effort}`
  const any = models.some((one) => one.available)
  return `${t(any ? "raise.thinks.usual" : "design.mind.none")}${any ? effort : ""}`
}
