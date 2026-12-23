/**
 * The palette commands every page has, and those of the v1 workbench
 * (presets, panels, layout editing), which exist only while v1 is the
 * chosen session shell. Called once from App.vue. The v2 session shell
 * registers its own commands.
 */

import { watch } from "vue"

import { useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { activeLayoutStore } from "@/composables/useActiveLayout"
import { toggleHud } from "@/ext/hud"
import { useLayoutStore } from "@/stores/layout"
import { usePaletteStore } from "@/stores/palette"
import { useTabsStore } from "@/stores/tabs"
import { useI18n } from "@/utils/i18n"
import { fireLayoutEditRequested, fireLayoutSaveAsRequested } from "@/utils/layoutEvents"

/** The commands of the v1 workbench now: layout editing, one per preset, one per panel, the logs. */
function workbenchCommands(layout) {
  const editing = [
    {
      id: "layout:edit",
      label: "Layout: enter edit mode",
      icon: "i-carbon-settings-edit",
      keywords: "customize panels",
      shortcut: "Ctrl+Shift+L",
      handler: () => fireLayoutEditRequested(),
    },
    {
      id: "layout:save-as",
      label: "Layout: save current as new preset",
      icon: "i-carbon-save",
      keywords: "preset",
      handler: () => fireLayoutSaveAsRequested(),
    },
    {
      id: "layout:reset-current",
      label: "Layout: reset current preset to default",
      icon: "i-carbon-reset",
      handler: () => {
        const active = activeLayoutStore()
        const id = active.activePresetId
        if (id) active.resetPresetToDefault(id)
      },
    },
  ]
  const presets = Object.values(layout.allPresets)
    .filter((preset) => preset?.id && !preset.id.startsWith("legacy-"))
    .map((preset) => ({
      id: `mode:${preset.id}`,
      label: `Mode: ${preset.label || preset.id}`,
      icon: "i-carbon-template",
      keywords: `preset ${preset.id}`,
      shortcut: preset.shortcut || "",
      handler: () => activeLayoutStore().switchPreset(preset.id),
    }))
  const panels = layout.visiblePanelList
    .filter((panel) => panel?.id && panel.id !== "status-bar")
    .map((panel) => ({
      id: `panel:${panel.id}`,
      label: `Panel: ${panel.label || panel.id}`,
      icon: "i-carbon-panel-expansion",
      keywords: `open ${panel.id}`,
      handler: () => {
        const target = (panel.preferredZones && panel.preferredZones[0]) || "main"
        activeLayoutStore().addSlotToZone(target, panel.id)
      },
    }))
  const logs = {
    id: "debug:open-logs",
    label: "Debug: open logs tab",
    icon: "i-carbon-catalog",
    handler: () => activeLayoutStore().switchPreset("debug"),
  }
  return [...editing, ...presets, ...panels, logs]
}

export function useBuiltinCommands() {
  const layout = useLayoutStore()
  const palette = usePaletteStore()
  const tabs = useTabsStore()
  const { isV2 } = useUiVersion()
  const { t } = useI18n()

  watch(
    () => t("palette.hud"),
    (label) =>
      palette.register({
        id: "hud:toggle",
        label,
        icon: "i-carbon-dashboard",
        keywords: "agents hud overlay running creatures tokens",
        handler: () => toggleHud(),
      }),
    { immediate: true },
  )

  watch(
    () => t("symbionts.invite"),
    (label) =>
      palette.register({
        id: "symbionts:invite",
        label,
        icon: "i-carbon-partnership",
        keywords: "symbiont kt-link claude code codex outside agent",
        handler: () => tabs.openTab({ kind: "symbiont", id: "symbiont" }),
      }),
    { immediate: true },
  )

  watch(
    () => (isV2.value ? [] : workbenchCommands(layout)),
    (now, before = []) => {
      const kept = new Set(now.map((c) => c.id))
      for (const { id } of before) if (!kept.has(id)) palette.unregister(id)
      for (const command of now) palette.register(command)
    },
    { immediate: true },
  )
}
