import "@/platform/i18n/studioTexts"

/** What a package is called on the page: the local project has no name of its own. */
export function packageName(pkg, t) {
  return pkg.local ? t("studioApp.ws.project") : pkg.name
}
