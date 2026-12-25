/** The one way a number of tokens is said as "in, of it cached, out". */

import { formatTokens } from "@/platform/cost/usage"
import { useI18n } from "@/platform/i18n/i18n"

/** A function from `{in, cached, out}` to its text; the cache is named when something came from it. */
export function useTokenWords() {
  const { t } = useI18n()
  return ({ in: read, cached, out }) =>
    t(cached > 0 ? "cost.tokensCached" : "cost.tokens", {
      in: formatTokens(read),
      cached: formatTokens(cached),
      out: formatTokens(out),
    })
}
