/** The words for a cost: the amount to pay, what a subscription pays, and what has no known price. */

import { costParts } from "@/platform/cost/cost"
import { useI18n } from "@/platform/i18n/i18n"

/** A number of tokens in a short form, as in 1.2M. */
export const shortCount = (n) =>
  new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n)

/** A function from a cost to `{main: {kind, text}, notes: [{kind, text}]}`. */
export function useCostWords() {
  const { t } = useI18n()
  return (cost, digits) => {
    const say = ({ kind, usd, tokens }) => {
      const dollars = usd?.toFixed(digits)
      const text =
        kind === "amount"
          ? `$${dollars}`
          : t(`cost.${kind}`, { usd: dollars, n: tokens && shortCount(tokens) })
      return { kind, text }
    }
    const { main, notes } = costParts(cost)
    return { main: say(main), notes: notes.map(say) }
  }
}
