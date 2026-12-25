import { extensionTabMeta } from "@/ext/host/registry"
import { firstSessionName } from "@/state/sessions/names/sessionName"

/** The name a session tab keeps; its id only when it has none. */
const kept = (tab) => firstSessionName([tab.config_name], tab.target) || tab.target

/** What a tab is called: the app's own pages through `t`, sessions and files by their own names. */
export function tabTitle(tab, t) {
  switch (tab.kind) {
    case "dashboard":
      return t("lab.rail.lab")
    case "attach":
      return kept(tab) ?? "attach"
    case "inspector":
      return `${kept(tab) ?? "agent"} · ${t("shell.tab.suffix.watch")}`
    case "session-viewer":
      return tab.config_name || tab.name || "session"
    case "saved-sessions":
      return t("lab.history.title")
    case "pearls":
      return t("pearl.list.title")
    case "waiting":
      return t("question.list")
    case "pearl":
      return tab.name || t("pearl.name")
    case "studio-editor":
      if (tab.entityKind === "creature") return `${tab.entity} · ${t("shell.tab.suffix.creature")}`
      if (tab.entityKind === "module") return `${tab.entity} · ${t("shell.tab.suffix.module")}`
      if (tab.entityKind === "workspace")
        return `${tab.workspace} · ${t("shell.tab.suffix.workspace")}`
      return t("shell.quick.studio")
    case "catalog":
    case "extensions":
      return t("lab.library.title")
    case "settings":
      return t("shell.quick.settings")
    case "admin":
      return t("admin.portal.title")
    case "stats":
      return t("shell.stats.title")
    case "symbiont":
      return tab.name || t("programs.section")
    case "code-editor":
      return tab.slug ?? "editor"
    case "gem":
      return tab.name || "Gems"
    case "graph":
      return tab.config_name
        ? `${tab.config_name} · ${t("graph.tab.suffix")}`
        : t("graph.tab.title")
    default:
      return extensionTabMeta(tab.kind)?.label ?? tab.label ?? tab.kind
  }
}
