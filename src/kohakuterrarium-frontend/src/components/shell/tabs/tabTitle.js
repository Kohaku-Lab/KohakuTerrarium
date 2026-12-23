import { extensionTabMeta } from "@/ext/registry"

/** What a tab is called: the app's own pages through `t`, sessions and files by their own names. */
export function tabTitle(tab, t) {
  switch (tab.kind) {
    case "dashboard":
      return t("lab.rail.lab")
    case "attach":
      return tab.config_name ?? tab.target ?? "attach"
    case "inspector":
      return `${tab.config_name ?? tab.target ?? "agent"} · ${t("shell.tab.suffix.watch")}`
    case "session-viewer":
      return tab.config_name || tab.name || "session"
    case "saved-sessions":
      return t("lab.history.title")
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
    case "stats":
      return t("shell.stats.title")
    case "symbiont":
      return tab.name || t("guests.mark")
    case "code-editor":
      return tab.slug ?? "editor"
    case "graph":
      return tab.config_name
        ? `${tab.config_name} · ${t("graph.tab.suffix")}`
        : t("graph.tab.title")
    default:
      return extensionTabMeta(tab.kind)?.label ?? tab.label ?? tab.kind
  }
}
