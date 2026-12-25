/** What to do for a machine that knows only a former address of this computer. */

// So long after a change the page may still see it: the server looks twice a minute.
const NOTICED_WITHIN_MS = 120_000

/**
 * The line for a machine that is away `since` a time in ms, "" where the address is not
 * why. `former` is `{address, until}` as the server tells it, `until` in seconds.
 */
export function addressNote(since, former, t) {
  if (!former || !since || since > former.until * 1000 + NOTICED_WITHIN_MS) return ""
  return t("machine.oldAddress", { address: former.address })
}
