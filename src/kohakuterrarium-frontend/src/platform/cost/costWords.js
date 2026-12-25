/** The words for a cost: the amount to pay, what was made, what a subscription pays, and what has no known price. */

import { formatTokens } from "@/platform/cost/usage"
import { costParts } from "@/platform/cost/cost"
import { useI18n } from "@/platform/i18n/i18n"

/** A function from a cost to `{main: {kind, text}, notes: [{kind, text}]}`. */
export function useCostWords() {
  const { t } = useI18n()
  return (cost, digits) => {
    const say = ({ kind, usd, tokens, n }) => {
      const dollars = usd?.toFixed(digits)
      const text =
        kind === "amount"
          ? `$${dollars}`
          : t(`cost.${kind}`, { usd: dollars, n: tokens ? formatTokens(tokens) : n })
      return { kind, text }
    }
    const { main, notes } = costParts(cost)
    return { main: say(main), notes: notes.map(say) }
  }
}
