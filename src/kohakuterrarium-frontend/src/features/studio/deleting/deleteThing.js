/** Deleting a creature, a team or a part in Studio, and bringing it back; each says itself how it went. */

import { ElMessage, ElMessageBox } from "element-plus"

import { useDeletedThingsStore } from "@/features/studio/deleting/deletedThings"
import { deletedAPI } from "@/features/studio/store/api"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioModuleStore } from "@/features/studio/store/module"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { inPageLanguage } from "@/platform/api/said"
import { goStudio, useStudioRoute } from "@/state/tabs/useStudioRoute"
import { useNotificationsStore } from "@/state/attention/notifications"
import "@/platform/i18n/deletionTexts"

const UNDO_MS = 10_000
const VIEWS = { creatures: "creature", teams: "team" }

/** Whether `route` of Studio shows `thing`. */
function isOpen(route, { kind, name }) {
  if (route.name !== name) return false
  return route.view === (VIEWS[kind] || "module") && (kind in VIEWS || route.kind === kind)
}

const messageOf = (err) => inPageLanguage(err?.raw || {}, "message") || err?.message || String(err)

async function confirmed(text, button, t) {
  try {
    await ElMessageBox.confirm(text, button, {
      type: "warning",
      confirmButtonText: button,
      cancelButtonText: t("common.cancel"),
    })
    return true
  } catch {
    return false
  }
}

/**
 * Delete `thing`, `{kind, name, title}` with the name of its folder or file. It can come back, so nothing
 * is asked, unless deleted things are kept for 0 days. Resolves to whether it is gone.
 */
export async function deleteThing(t, thing) {
  const deleted = useDeletedThingsStore()
  const ws = useStudioWorkspaceStore()
  const creature = useStudioCreatureStore()
  const { title } = thing
  if (!deleted.known) await deleted.load()
  if (deleted.known && !deleted.days)
    if (!(await confirmed(t("studioDelete.askNow", { name: title }), t("common.delete"), t)))
      return false
  // What was typed a moment ago comes back with it.
  const part = useStudioModuleStore()
  if (thing.kind === "creatures" && creature.name === thing.name && creature.dirty)
    await creature.save()
  if (part.kind === thing.kind && part.name === thing.name && part.dirty) await part.save()
  if (isOpen(useStudioRoute().route.value, thing)) goStudio({ view: "overview" })
  try {
    const done = await deletedAPI.put(thing)
    await deleted.load()
    tell(t, thing, done)
  } catch (err) {
    ElMessage.error(t("studioDelete.failed", { name: title, message: messageOf(err) }))
    return false
  } finally {
    void ws.refresh().catch(() => {})
  }
  return true
}

function tell(t, { kind, title }, { aside, users, together = [] }) {
  const names = [...users.creatures, ...users.teams, ...(users.gems || [])].join(", ")
  const said = [names && t("studioDelete.usedBy", { names })]
  if (together.length) said.push(t("studioDelete.together", { names: together.join(", ") }))
  if (kind in VIEWS) said.push(t("studioDelete.talks"))
  // Brought back from the list, it needs the notice no more.
  const isThere = () => useDeletedThingsStore().items.some((one) => one.id === aside)
  useNotificationsStore().push({
    level: names ? "warn" : "ok",
    title: t("studioDelete.done", { name: title }),
    body: said.filter(Boolean).join(" ").replaceAll("。 ", "。"),
    actions: aside
      ? [{ label: t("recentlyDeleted.restore"), run: () => bringThingsBack(t, [aside]) }]
      : [],
    timeoutMs: names ? 2 * UNDO_MS : UNDO_MS,
    until: isThere() ? () => !isThere() : null,
  })
}

/** Bring the deletions `ids` back. */
export async function bringThingsBack(t, ids) {
  try {
    const { restored, failed } = await useDeletedThingsStore().restore(ids)
    for (const { title, name, was } of restored) {
      if (name === was) ElMessage.success(t("recentlyDeleted.back", { name: title }))
      else ElMessage.warning(t("studioDelete.backAs", { was: title, name }))
    }
    for (const one of failed) {
      const message = inPageLanguage(one, "error")
      ElMessage.error(t("recentlyDeleted.notBack", { names: one.title, message }))
    }
  } catch (err) {
    ElMessage.error(t("recentlyDeleted.failed", { message: messageOf(err) }))
  }
  void useStudioWorkspaceStore()
    .refresh()
    .catch(() => {})
}

/** Delete `items` of the list for good after one question, or all with null, which take `size`. */
export async function endThings(t, items, size = "") {
  const question = items
    ? t("recentlyDeleted.ask", { name: items[0].title })
    : t("recentlyDeleted.askEmpty", { size })
  if (!(await confirmed(question, t("recentlyDeleted.end"), t))) return
  try {
    const held = await useDeletedThingsStore().end(items && items.map((one) => one.id))
    if (held.length) ElMessage.warning(t("recentlyDeleted.held", { names: held.join(", ") }))
  } catch (err) {
    ElMessage.error(t("recentlyDeleted.failed", { message: messageOf(err) }))
  }
}
