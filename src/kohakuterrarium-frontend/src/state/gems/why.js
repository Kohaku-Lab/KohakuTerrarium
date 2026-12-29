/** Why a Gems woke up, and what stopped it, in words. */

/** The words for why a Gem woke up. */
export const whyText = (why, t) =>
  why.kind === "other"
    ? why.text
    : t(`gems.why.${why.kind}${why.text ? "Text" : ""}`, { text: why.text })

/** The words for what kept a wake from its end; with `whole` also those of the error itself. */
export function troubleText(trouble, t, { whole = false } = {}) {
  if (!trouble) return ""
  const said = (trouble.text || "").replace(/[.\s]+$/, "")
  if (trouble.kind === "other") return said
  const words = t(`gems.trouble.${trouble.kind}`)
  return whole && said ? `${words} · ${said}` : words
}
