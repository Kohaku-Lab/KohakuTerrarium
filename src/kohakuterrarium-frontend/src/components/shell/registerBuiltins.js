/**
 * Register the built-in tab kinds. Each phase enables more kinds:
 *
 *   Phase 2 — none (PlaceholderTab is the fallback)
 *   Phase 3 — kind: "inspector"
 *   Phase 4 — kind: "dashboard"
 *   Phase 5 — kinds: "attach", "session-viewer", "studio-editor",
 *             "catalog", "settings", "code-editor"
 */

import { GemTab } from "@/features/gems/lazy"
import { registerTabKind } from "@/stores/tabKindRegistry"
import { lazyView } from "@/utils/lazyView"

import HomeTab from "@/components/shell/tabs/HomeTab.vue"
import { loadSessionShell } from "@/components/shell/touch/lazyParts"
import { SymbiontTab } from "@/features/symbionts/lazy"

const AttachTab = lazyView(async () => {
  // The tab always draws the session shell: ask for both at once.
  const [tab] = await Promise.all([
    import("@/components/shell/tabs/AttachTab.vue"),
    loadSessionShell(),
  ])
  return tab
})
const GraphTab = lazyView(() => import("@/components/graph/GraphTab.vue"))
const SavedSessionsTab = lazyView(() => import("@/components/shell/tabs/SavedSessionsTab.vue"))
const AgentInspectorTab = lazyView(() => import("@/components/shell/tabs/AgentInspectorTab.vue"))
const SessionViewerTab = lazyView(() => import("@/components/shell/tabs/SessionViewerTab.vue"))
const SettingsTab = lazyView(() => import("@/components/shell/tabs/SettingsTab.vue"))
const CatalogTab = lazyView(() => import("@/components/shell/tabs/CatalogTab.vue"))
const StatsTab = lazyView(() => import("@/components/shell/tabs/StatsTab.vue"))
const StudioEditorTab = lazyView(() => import("@/components/shell/tabs/StudioEditorTab.vue"))
const CodeEditorTab = lazyView(() => import("@/components/shell/tabs/CodeEditorTab.vue"))
const AdminTab = lazyView(() => import("@/components/shell/tabs/AdminTab.vue"))

let _registered = false

export function registerBuiltinTabKinds() {
  if (_registered) return
  _registered = true

  // ── Phase 3 — Inspector ───────────────────────────────────────
  // The inspector IS the session-history-viewer bound to the live
  // session id (UXI-01); there are no separate inner tabs.
  registerTabKind({ kind: "inspector", component: AgentInspectorTab })

  // The home tab: the lab bench, or Studio in Studio mode.
  registerTabKind({ kind: "dashboard", component: HomeTab })

  // ── Phase 5 — AttachTab + thin embeds ─────────────────────────
  registerTabKind({ kind: "attach", component: AttachTab })
  registerTabKind({ kind: "session-viewer", component: SessionViewerTab })
  registerTabKind({ kind: "saved-sessions", component: SavedSessionsTab })
  registerTabKind({ kind: "stats", component: StatsTab })
  // Studio uses a file-tree + Monaco master-detail layout that
  // genuinely needs horizontal room — Monaco on a phone is fiddly
  // even ignoring the missing tree pane. On compact it shows an
  // UnderDensityPlaceholder with a "switch to desktop mode" button.
  // Catalog/Registry already reflows via Tailwind grid breakpoints
  // (1 → 2 → 3 columns) so no gating needed.
  registerTabKind({ kind: "studio-editor", component: StudioEditorTab, minDensity: "regular" })
  registerTabKind({ kind: "catalog", component: CatalogTab })
  registerTabKind({ kind: "extensions", component: CatalogTab })
  registerTabKind({ kind: "settings", component: SettingsTab })
  registerTabKind({ kind: "code-editor", component: CodeEditorTab })
  // Admin portal (L4 user/invitation/token management). The launcher is
  // gated on the admin role in the rail; the tab itself re-checks.
  registerTabKind({ kind: "admin", component: AdminTab })
  // `gem` sets one up, `gem:<id>` is the page of one.
  registerTabKind({ kind: "gem", component: GemTab })
  // Graph view: `graph` is the all-sessions surface, `graph:<session>`
  // opens scoped to one session. `graph-editor` keeps persisted tabs alive.
  registerTabKind({ kind: "graph", component: GraphTab })
  registerTabKind({ kind: "graph-editor", component: GraphTab })
  registerTabKind({ kind: "symbiont", component: SymbiontTab })
}
