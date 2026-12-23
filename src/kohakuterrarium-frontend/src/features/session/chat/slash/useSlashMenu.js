/**
 * The "/" menu of the session chat: every command and skill of the creature the
 * conversation belongs to. A command with a place of its own in `pages`
 * ({name: open}) opens that unless the place is closed to the account; another one
 * runs or goes into the draft.
 *
 * `choose(entry, { complete })` returns whether the draft now holds a command to
 * send; with `complete` it only writes the name. `noteSent(target)` counts what
 * was sent for the group of the most used ones.
 */

import { arrangeCommands, pickOutcome, useKey } from "@/features/session/chat/slash/commandCatalog"
import { useCommandUse } from "@/features/session/chat/slash/commandUse"
import { useSlashCommandCompletion } from "@/features/chat/composer/slash/useSlashCommandCompletion"
import { useAccessStore } from "@/platform/hosts/access"

export function useSlashMenu({ chat, inputText, tabKey, pages = {}, onPage }) {
  const { used, note } = useCommandUse()
  const access = useAccessStore()
  const opens = (name) => Object.hasOwn(pages, name) && access.isOpen(name)
  const arrange = (inventory) => arrangeCommands(inventory, { used: used.value, opens })
  const slash = useSlashCommandCompletion({ chat, inputText, activeTabKey: tabKey, arrange })

  function choose(entry, { complete = false } = {}) {
    if (!entry) return false
    const outcome = complete ? "fill" : pickOutcome(entry, inputText.value)
    if (outcome !== "open") {
      slash.choose(entry)
      return outcome === "run"
    }
    note(useKey(entry))
    slash.clearTarget()
    inputText.value = ""
    onPage?.()
    pages[entry.opens]()
    return false
  }

  function noteSent(target) {
    if (!target) return
    const { commands = [] } = chat.commandInventoryByTab?.[tabKey.value] || {}
    const named = (entry) => [entry.name, ...(entry.aliases || [])].includes(target.name)
    const name = target.type === "command" ? commands.find(named)?.name : target.name
    note(useKey({ type: target.type, name: name || target.name }))
  }

  return { ...slash, choose, noteSent }
}
