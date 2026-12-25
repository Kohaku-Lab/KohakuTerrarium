/**
 * Fails a build in which the first screen loads something only a later click needs,
 * and names the imports that bring it.
 */

const parts = (names) => names.split(" ").join("|")

/** What must not be reached from main.js through static imports, by name. */
export const LATER = {
  "shell of one kind of device":
    /\/src\/features\/(?:(?:history\/list\/touch|lab\/(?:desktop|touch)|phone|shell\/(?:rail|tabs\/strip|touch))\/.*|lab\/shared\/(?:EarlyRows|KeptPlace))\.vue/,
  settings:
    /\/src\/features\/(?:drives\/settings\/|settings\/(?:(?:account|lab|layout|modals|models|modules|providers|sections|software)\/|[^/]+\.vue|remote\/(?!DeviceRequest).*\.vue|audit\/(?!AuditCount).*\.vue))/,
  "setup guide": /\/src\/features\/setup\/(?:lessons|screen|settings)\//,
  "host dialogs": /\/src\/features\/accounts\/hosts\/(?:add|edit|fields|list)\//,
  chat: /\/src\/features\/(?:canvas\/cards\/|chat\/(?:(?:composer\/slash|column|message|tools|who)\/.*\.vue|composer\/Attach|message\/(?:refused\/(?!fileNote\.js)|row\/)|tools\/bodies\/)|files\/CodeFileView|screen\/.*\.vue)/,
  session:
    /\/src\/features\/(?:session\/.*\.vue|history\/(?:viewer\/|search\/BuildEmbeddingsModal)|newSession\/(?:ConfigPicker|LocalPathField))/,
  studio: /\/src\/features\/studio\/.*\.vue/,
  "editor and library": /\/src\/features\/(?:catalog\/[^/]+\.vue|editor\/[^/]+$|chat\/subagent\/)/,
  "folder picker": /\/DirectoryPickerDialog\.vue/,
  "desktop and overlay settings": /\/(?:DesktopFirstRun|OverlaysSettings)\.vue/,
  "other languages": /\/src\/platform\/i18n\/locales\/(?:.*[/=.])?(?:zh-CN|zh-TW|ja|ko|de)\b/,
  "Element Plus part": new RegExp(
    `/element-plus/es/components/(?:${parts("autocomplete checkbox collapse date-picker date-picker-panel dialog drawer dropdown input-number popover popper progress radio select select-v2 slider switch table tabs tag time-picker tooltip virtual-list")})/`,
  ),
  library: new RegExp(
    `/node_modules/(?:${parts("@mermaid-js @popperjs @tanstack @vue-flow @xterm cytoscape dayjs elkjs highlight.js katex markdown-it mermaid monaco-editor splitpanes vditor")})/`,
  ),
}

const posix = (id) => `/${id.replaceAll("\\", "/")}`

/** Each module of `later` loaded with the first screen: `{what, path}`, `path` from the entry to it. */
export function startupLeaks(ids, getModuleInfo, later = LATER) {
  const found = []
  const seen = new Set()
  const queue = ids.filter((id) => getModuleInfo(id)?.isEntry).map((id) => [id])
  while (queue.length) {
    const path = queue.shift()
    const id = path.at(-1)
    if (seen.has(id)) continue
    seen.add(id)
    const what = Object.keys(later).find((name) => later[name].test(posix(id)))
    // What it imports itself is there because of it.
    if (what) found.push({ what, path })
    else for (const next of getModuleInfo(id)?.importedIds || []) queue.push([...path, next])
  }
  return found
}

/** Vite plugin that stops the build at the first screen's first such module. */
export function startupGuard() {
  return {
    name: "kt-startup-guard",
    apply: "build",
    buildEnd(error) {
      if (error) return
      const leaks = startupLeaks([...this.getModuleIds()], (id) => this.getModuleInfo(id))
      if (!leaks.length) return
      const lines = leaks.map(({ what, path }) => `${what}: ${path.map(posix).join("\n    > ")}`)
      this.error(`loaded with the first screen, load it on its click:\n  ${lines.join("\n  ")}`)
    },
  }
}
