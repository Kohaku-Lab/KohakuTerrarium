/** Whose the copy of a part of a package is, in the words of its button and its message. */

import "@/platform/i18n/studioTexts"

/**
 * The texts for copying out of `pkg` (`{shared, writable}` of the server). A limited
 * account has a project of its own; the other accounts of a server share one.
 */
export function copyTexts(pkg) {
  const together = !!pkg?.shared && !!pkg.writable
  return together
    ? { button: "studioApp.package.copyShared", done: "studioApp.package.copiedShared" }
    : { button: "studioApp.package.copy", done: "studioApp.package.copied" }
}
