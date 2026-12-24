/** Why a Gems woke up, in words. */

/** The words for why a Gem woke up. */
export const whyText = (why, t) =>
  why.kind === "other"
    ? why.text
    : t(`gems.why.${why.kind}${why.text ? "Text" : ""}`, { text: why.text })
