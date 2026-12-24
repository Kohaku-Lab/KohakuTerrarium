/**
 * The places of the session that built-in commands stand for: command name →
 * function that opens it, for the creature of the conversation `tabKey`.
 */

import { creatureOfTab } from "@/features/session/model/phone/phoneModel"
import { openSettingsPage } from "@/features/settings/store/settingsNav"
import { fireModelConfigOpen } from "@/features/shell/palette/layoutEvents"

/** Opens the choice of a model for the creature of the conversation `tab`. */
export function openModel(ctx, tab) {
  if (!ctx.phone.value) return fireModelConfigOpen({ instanceId: ctx.instanceId.value, tab })
  ctx.openSheet("model", {
    agent: creatureOfTab(ctx.instance.value, tab, ctx.chat._rootSourceName),
  })
}

export function commandPages(ctx, tabKey) {
  const { chat } = ctx

  function widget(id) {
    ctx.setTab("chat")
    if (ctx.widget.value !== id) ctx.openWidget(id)
  }

  function systemPrompt() {
    ctx.debugView.value = "prompt"
    ctx.setTab("debug")
  }

  const pages = {
    status: () => ctx.setTab("status"),
    jobs: () => widget("jobs"),
    drives: () => widget("drives"),
    channels: () => widget("channels"),
    memory: () => widget("scratchpad"),
    plugin: () => widget("plugins"),
    module: () => ctx.openSettings("modules"),
    tool_options: () => ctx.openSettings("modules"),
    workspace: () => ctx.openSettings("workspace"),
    env: () => ctx.openSettings("env"),
    triggers: () => ctx.openSettings("triggers"),
    system_prompt: systemPrompt,
    model: () => openModel(ctx, chat.activeTab),
    spawn: () => ctx.openAdd("creature"),
    settings: openSettingsPage,
    exit: () => ctx.stop(),
  }

  /** Pages show the creature whose conversation is the active one. */
  const forCreature = (open) => () => {
    if (tabKey.value && tabKey.value !== chat.activeTab) chat.openTab(tabKey.value)
    open()
  }
  return Object.fromEntries(Object.entries(pages).map(([name, open]) => [name, forCreature(open)]))
}
