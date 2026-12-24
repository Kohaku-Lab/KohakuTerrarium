/**
 * Drive record actions with user feedback, shared by every surface that
 * manages drives (the full Drives panel and the compact Creature State tab)
 * so their behaviour cannot drift.
 *
 * Every handler goes through the drives store, which owns CAS revisions,
 * idempotency keys, and conflict reloads; this layer only adds the toast and
 * the create-scope defaulting.
 */

import { ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { useDriveText } from "@/features/drives/store/useDriveText"

function _read(source) {
  if (typeof source === "function") return source()
  if (source && typeof source === "object" && "value" in source) return source.value
  return source
}

export function useDriveActions(store, { sessionId = null } = {}) {
  const { t, status: statusWord } = useDriveText()
  const saving = ref(false)
  const replaying = ref(null)

  const buttons = () => ({ confirmButtonText: t("ask.ok"), cancelButtonText: t("edit.cancel") })

  async function runAction(fn, okMsg) {
    const res = await fn()
    if (res.ok) ElMessage.success(okMsg)
    else if (res.conflict) ElMessage.warning(t("said.reloaded"))
    else ElMessage.error(res.detail || t("said.failed"))
    return !!res.ok
  }

  /** Create a record; resolves true when the editor may close. */
  async function onCreate(request) {
    saving.value = true
    try {
      // A graph-scoped Drive lives in this session's graph; a creature-scoped
      // one carries the picked creature id from the editor — never override it
      // with the graph id (R1-38).
      const scope_id = request.scope_type === "creature" ? request.scope_id : _read(sessionId)
      const res = await store.create({ ...request, scope_id })
      if (res.ok) {
        ElMessage.success(t("said.created"))
        return true
      }
      ElMessage.error(res.detail || t("said.createFailed"))
      return false
    } finally {
      saving.value = false
    }
  }

  /** Save an edit; resolves true when the editor may close. */
  async function onSave({ patch, expectedRevision }) {
    saving.value = true
    try {
      // Thread the editor's captured base revision through unchanged so a stale
      // draft conflicts instead of overwriting a newer record (R1-35).
      const res = await store.update(store.selectedId, patch, expectedRevision)
      if (res.ok) {
        ElMessage.success(t("said.saved"))
        return true
      }
      if (res.conflict) ElMessage.warning(t("said.compare"))
      else ElMessage.error(res.detail || t("said.saveFailed"))
      return false
    } finally {
      saving.value = false
    }
  }

  function onTransition(target, opts) {
    return runAction(
      () => store.transition(store.selectedId, target, opts),
      t("said.moved", { status: statusWord(target) }),
    )
  }

  function onWake() {
    return runAction(() => store.wake(store.selectedId), t("said.woken"))
  }

  function assignTo(creatureId) {
    return runAction(() => store.assign(store.selectedId, creatureId), t("said.assigned"))
  }

  async function onAssign() {
    const id = store.selectedId
    try {
      const { value } = await ElMessageBox.prompt(t("ask.assign"), t("ask.assignTitle"), {
        ...buttons(),
        inputPlaceholder: "creature-id",
      })
      if (value) return await runAction(() => store.assign(id, value), t("said.assigned"))
    } catch {
      /* cancelled */
    }
    return false
  }

  function onUnassign() {
    return runAction(() => store.unassign(store.selectedId), t("said.unassigned"))
  }

  async function onTransferOwner() {
    const id = store.selectedId
    try {
      const { value } = await ElMessageBox.prompt(t("ask.owner"), t("ask.ownerTitle"), {
        ...buttons(),
        inputPlaceholder: "kind:identity",
      })
      if (value) return await runAction(() => store.setOwner(id, value), t("said.transferred"))
    } catch {
      /* cancelled */
    }
    return false
  }

  function onProgress(summary) {
    return runAction(() => store.reportProgress(store.selectedId, summary), t("said.progress"))
  }

  async function onProposeTerminal() {
    const res = await store.propose(store.selectedId, "completed")
    if (res.ok && res.pending) ElMessage.info(t("said.proposed"))
    else if (res.ok) ElMessage.success(t("said.completed"))
    else if (res.conflict) ElMessage.warning(t("said.reloaded"))
    else ElMessage.error(res.detail || t("said.proposeFailed"))
    return !!res.ok
  }

  function onVerifyTerminal(approved) {
    if (approved) return runAction(() => store.approve(store.selectedId), t("said.approved"))
    // No dedicated reject route; block the Drive so it leaves the pending
    // terminal state and can be reworked.
    return runAction(
      () => store.transition(store.selectedId, "blocked", { reason: "verification rejected" }),
      t("said.rejected"),
    )
  }

  async function onReplay(deliveryId) {
    replaying.value = deliveryId
    try {
      const res = await store.replayDelivery(store.selectedId, deliveryId)
      if (res.ok) ElMessage.success(t("said.replayed"))
      else ElMessage.error(res.detail || t("said.replayFailed"))
      return !!res.ok
    } finally {
      replaying.value = null
    }
  }

  return {
    saving,
    replaying,
    onCreate,
    onSave,
    onTransition,
    onWake,
    assignTo,
    onAssign,
    onUnassign,
    onTransferOwner,
    onProgress,
    onProposeTerminal,
    onVerifyTerminal,
    onReplay,
  }
}
