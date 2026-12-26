/**
 * What the keyboard and the command palette can do in the v2 session that
 * takes the keyboard: go to a session tab (Ctrl+1 to Ctrl+6 in tab order),
 * open a tool or an extension panel, invite an outside agent, and open the server logs. The commands
 * exist only while such a session is on screen.
 */

import { computed, onBeforeUnmount, onMounted, watch } from "vue"

import { MORE_ITEMS, sessionTabs } from "@/features/session/model/sessionModel"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { dockPanelList } from "@/ext/kinds/panels/dockPanels"
import { useAccessStore } from "@/platform/hosts/access"
import { usePaletteStore } from "@/state/palette/palette"

export const SESSION_COMMAND = "session:"

const TOOLS = [
  ...MORE_ITEMS,
  { id: "drives", icon: "i-carbon-task", target: "widget" },
  { id: "jobs", icon: "i-carbon-play-outline", target: "widget" },
  { id: "canvas", icon: "i-carbon-paint-brush", target: "side" },
]

let shells = 0

/**
 * The commands of a session: its pages, whom to invite and, but on a `phone` with one column, its
 * tools. `touch` says whether the pages are those of the touch shell, `keys` whether Ctrl and a
 * digit open them.
 */
export function useSessionCommands(ctx, { phone, touch = phone, keys = () => !phone.value }) {
  const t = useV2T()
  const palette = usePaletteStore()
  const access = useAccessStore()
  const prefix = `${SESSION_COMMAND}${++shells}:`

  function openTool(tool) {
    if (tool.target === "side") return ctx.openSide(tool.id)
    ctx.setTab("chat")
    if (ctx.widget.value !== tool.id) ctx.openWidget(tool.id)
  }

  function openLogs() {
    ctx.debugView.value = "logs"
    ctx.setTab("debug")
  }

  const commands = computed(() => {
    if (!ctx.focused.value) return []
    const tabs = sessionTabs(touch.value).map((tab, i) => ({
      id: `tab:${tab.id}`,
      label: t("command.tab", { name: t(`tab.${tab.id}`) }),
      icon: tab.icon,
      shortcut: keys() ? `Ctrl+${i + 1}` : "",
      handler: () => ctx.setTab(tab.id),
    }))
    const invite = {
      id: "invite",
      label: t("command.invite"),
      icon: "i-carbon-partnership",
      keywords: "claude code codex agy antigravity agent symbiont invite",
      handler: () => {
        ctx.setTab("chat")
        ctx.openAdd("guest")
      },
    }
    if (phone.value) return [...tabs, invite]
    const tools = TOOLS.filter((tool) => access.isOpen(tool.id)).map((tool) => ({
      id: `tool:${tool.id}`,
      label: t("command.tool", { name: t(`${tool.target}.${tool.id}.title`) }),
      icon: tool.icon,
      handler: () => openTool(tool),
    }))
    const panels = dockPanelList().map((panel) => ({
      id: `panel:${panel.key}`,
      label: t("command.tool", { name: panel.label }),
      icon: panel.icon,
      handler: () => openTool({ id: panel.key, target: "widget" }),
    }))
    const logs = {
      id: "logs",
      label: t("command.logs"),
      icon: "i-carbon-catalog",
      handler: openLogs,
    }
    return [...tabs, invite, ...tools, ...panels, ...(access.isOpen("logs") ? [logs] : [])]
  })

  watch(
    commands,
    (now, before = []) => {
      const kept = new Set(now.map((c) => c.id))
      for (const { id } of before) if (!kept.has(id)) palette.unregister(prefix + id)
      for (const command of now) palette.register({ ...command, id: prefix + command.id })
    },
    { immediate: true },
  )

  // A terminal takes Ctrl and a digit as input of its own.
  function onKeydown(e) {
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.defaultPrevented) return
    if (e.target?.closest?.(".xterm")) return
    const command = commands.value.find((c) => c.shortcut === `Ctrl+${e.key}`)
    if (!command) return
    e.preventDefault()
    command.handler()
  }

  onMounted(() => window.addEventListener("keydown", onKeydown))
  onBeforeUnmount(() => {
    window.removeEventListener("keydown", onKeydown)
    for (const { id } of commands.value) palette.unregister(prefix + id)
  })
}
