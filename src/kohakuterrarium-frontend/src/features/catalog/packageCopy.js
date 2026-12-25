/** Whose the copy of a part of a package is, in the words of its button and its message. */

import "@/platform/i18n/studioTexts"

/** The texts for copying out of `pkg`; `copy_shared`: into the project everybody uses. */
export function copyTexts(pkg) {
  return pkg?.copy_shared
    ? { button: "studioApp.package.copyShared", done: "studioApp.package.copiedShared" }
    : { button: "studioApp.package.copy", done: "studioApp.package.copied" }
}
