/** What to do for a machine that knows only a former address of this computer. */

// So long after a change the page may still see it: the server looks twice a minute.
const NOTICED_WITHIN_MS = 120_000

/**
 * The line for a machine that is away `since` a time in ms, "" where the address is not
 * why. `joining` is what the server tells: the `address` of now and the `former_addresses`,
 * `{address, until}` with `until` in seconds, oldest first.
 */
export function addressNote(since, joining, t) {
  const former = joining?.former_addresses || []
  const known = since && former.find(({ until }) => since <= until * 1000 + NOTICED_WITHIN_MS)
  if (!known || known.address === joining.address) return ""
  return t("machine.oldAddress", { address: known.address })
}
