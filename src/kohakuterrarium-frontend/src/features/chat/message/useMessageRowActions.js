import { computed, nextTick, onScopeDispose, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { useMessageEditDraft } from "./row/messageEditDrafts"

import {
  buildEditedMessageParts,
  contentToEditableDraft,
  formatBytes,
  MAX_ATTACHMENT_BYTES,
  MAX_IMAGE_BYTES,
  validateAttachment,
} from "@/features/chat/composer/chatAttachments"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { answerText, rowText } from "./answers.js"
import { snapshotContent } from "./contentSnapshot.js"
import { useMessageActions } from "./messageActions.js"
import { fitPicture, isPictureOver } from "./pictureFit.js"

const COPIED_MS = 2000

/** Extract plain text from content that may be a string or array of content parts. */
export function contentToText(content) {
  if (typeof content === "string") return content
  if (Array.isArray(content)) {
    return content
      .filter((p) => p?.type === "text")
      .map((p) => p.text || "")
      .join("\n")
  }
  return ""
}

// Same IME semantics the composer uses: a keydown that is mid-composition (or
// the legacy keyCode 229) must never commit or cancel the inline editor.
function isComposingKey(event) {
  return !!event && (event.isComposing === true || event.keyCode === 229)
}

function logicalKey(message) {
  if (!message) return null
  const id = message.id ?? message.eventId ?? null
  const locator = message.locator ?? null
  const eventId = locator?.eventId ?? null
  const turnIndex = locator?.turnIndex ?? message.turnIndex ?? null
  if (id == null && eventId == null) return null
  return JSON.stringify([id, eventId, turnIndex, locator?.branchId ?? null])
}

export function useMessageRowActions({ props, chat, messageTab, writeClipboard, t, getViewOwner }) {
  // Whether the row's copy button shows that its text is in the clipboard.
  const copied = ref(false)
  let copiedTimer = 0
  let alive = true
  onScopeDispose(() => {
    alive = false
    clearTimeout(copiedTimer)
  })

  const { getViewOwner: seamOwner, saverFor } = useMessageActions() || {}
  const viewOwner = getViewOwner ?? seamOwner
  const captureViewOwner = () => (typeof viewOwner === "function" ? viewOwner() : null)
  const targetKey = () =>
    JSON.stringify([
      chat._instanceId,
      chat._instanceGraphId,
      chat._instanceGeneration,
      messageTab.value,
      captureViewOwner(),
      !Array.isArray(chat.tabs) || chat.tabs.includes(messageTab.value),
    ])
  let targetRevision = 0
  let rowRevision = 0
  watch(
    targetKey,
    () => {
      targetRevision++
    },
    { flush: "sync" },
  )
  watch(
    () => logicalKey(props.message),
    () => {
      rowRevision++
    },
    { flush: "sync" },
  )
  const captureTarget = () => {
    const key = targetKey()
    const revision = targetRevision
    return () => targetKey() === key && targetRevision === revision
  }
  const draft = useMessageEditDraft(
    () => JSON.stringify([targetKey(), logicalKey(props.message)]),
    targetKey,
  )
  const {
    editing,
    editText,
    editAttachments,
    editSourceContent,
    editTextRestricted,
    editSaving,
    editError,
  } = draft
  const editTextareaEl = ref(null)
  const editImageInputEl = ref(null)
  const editFileInputEl = ref(null)

  const branchOperation = computed(() => chat.branchOperationByTab[messageTab.value] || null)
  const branchOperationBusy = computed(() => branchOperation.value != null)
  const branchOperationError = computed(
    () => chat.branchOperationErrorByTab[messageTab.value] || "",
  )
  const branchOperationPhase = computed(() => branchOperation.value?.phase || null)
  /** True only on the row that owns the pending branch operation:
   *  the user row whose ``turnIndex`` matches the operation's
   *  (edit: the edited row; regenerate: the turn's user row); when the
   *  operation carries no turnIndex, the last user row of the tab.
   *  Rows compare via ``logicalKey`` — reactive proxies never compare
   *  equal by reference. */
  const ownsBranchOperation = computed(() => {
    const op = branchOperation.value
    if (!op) return false
    const msgs = chat?.messagesByTab?.[messageTab.value]
    if (!Array.isArray(msgs)) return false
    if (props.message?.role !== "user") return false
    if (op.turnIndex != null) return props.message?.turnIndex === op.turnIndex
    const rowKey = logicalKey(props.message)
    for (let i = msgs.length - 1; i >= 0; i--) {
      if (msgs[i]?.role === "user") return logicalKey(msgs[i]) === rowKey
    }
    return false
  })

  async function _writeClipboard(text) {
    const ownsTarget = captureTarget()
    const row = rowRevision
    try {
      await writeClipboard(text)
      return true
    } catch (err) {
      if (alive && ownsTarget() && rowRevision === row) ElMessage.error(t("chat.copyFailed"))
      return false
    }
  }

  async function _copyAndShow(text) {
    const done = await _writeClipboard(text)
    clearTimeout(copiedTimer)
    copied.value = done
    if (done) copiedTimer = setTimeout(() => (copied.value = false), COPIED_MS)
    return done
  }

  function copyMessage() {
    return _copyAndShow(contentToText(props.message.contentParts || props.message.content))
  }

  function copyAssistantText() {
    return _copyAndShow(wholeAnswer())
  }

  /** What the answer that ends at this row says, or the row alone when its place is not known. */
  function wholeAnswer() {
    const rows = chat?.messagesByTab?.[messageTab.value]
    const index = props.messageIdx
    const known = rows?.[index] && logicalKey(rows[index]) === logicalKey(props.message)
    return known ? answerText(rows, index) : rowText(props.message)
  }

  function startEdit() {
    const sourceContent =
      props.message.rawContent ?? props.message.contentParts ?? props.message.content
    if (
      Array.isArray(sourceContent) &&
      sourceContent.some((part) => !["text", "image_url", "file"].includes(part?.type))
    ) {
      editError.value = t("chat.editUnsupportedParts")
      return
    }
    editError.value = ""
    const next = contentToEditableDraft(sourceContent)
    editSourceContent.value = next.sourceContent
    editTextRestricted.value = !!next.textRestricted
    editText.value = next.text
    editAttachments.value = next.attachments
    editing.value = true
    nextTick(() => {
      if (!editTextRestricted.value) editTextareaEl.value?.focus()
    })
  }

  function cancelEdit(event) {
    if (isComposingKey(event)) return
    if (editSaving.value) return
    editing.value = false
    editText.value = ""
    editAttachments.value = []
    editSourceContent.value = null
    editTextRestricted.value = false
  }

  function _attachmentError(error) {
    if (!error) return
    if (error.code === "too-large") {
      ElMessage.error(
        `${error.name} is too large (${formatBytes(error.size)} > ${formatBytes(error.limit)})`,
      )
    } else if (error.code === "not-image") {
      ElMessage.error(`${error.name} is not an image file`)
    }
  }

  function _makeEditAttachment(file, kind, originalIndex) {
    const error = validateAttachment(file, kind)
    if (error) {
      _attachmentError(error)
      return null
    }
    const attachment = {
      id: `${originalIndex == null ? "new" : "replace"}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      file,
      name: file.name,
      kind,
    }
    if (Number.isInteger(originalIndex)) attachment.originalIndex = originalIndex
    return attachment
  }

  function _pushEditAttachment(file, kind) {
    const attachment = _makeEditAttachment(file, kind)
    if (!attachment) return false
    editAttachments.value.push(attachment)
    return true
  }

  function replaceEditAttachment(index, file, kind) {
    const current = editAttachments.value[index]
    if (!current) return false
    const originalIndex = Number.isInteger(current.originalIndex)
      ? current.originalIndex
      : undefined
    const nextKind = kind || current.kind || "file"
    const attachment = _makeEditAttachment(file, nextKind, originalIndex)
    if (!attachment) return false
    const copy = [...editAttachments.value]
    copy[index] = attachment
    editAttachments.value = copy
    return true
  }

  async function onEditFileChange(e, kind = "file") {
    const targetIndex = e.target?.dataset?.editTarget
    const files = Array.from(e.target.files || [])
    e.target.value = ""
    const replaces = targetIndex != null && targetIndex !== ""
    const replaced = replaces ? editAttachments.value[Number(targetIndex)] : null
    if (replaces && !replaced) return
    const row = rowRevision
    const ownsTarget = captureTarget()
    for (const chosen of replaces ? files.slice(0, 1) : files) {
      const over = isPictureOver(chosen, kind, MAX_IMAGE_BYTES)
      const file = over ? await fitPicture(chosen, MAX_IMAGE_BYTES) : chosen
      if (over && !(editing.value && ownsTarget() && rowRevision === row)) return
      if (replaces) replaceEditAttachment(editAttachments.value.indexOf(replaced), file, kind)
      else _pushEditAttachment(file, kind)
    }
  }

  function removeEditAttachment(index) {
    editAttachments.value.splice(index, 1)
  }

  async function confirmEdit(event) {
    if (isComposingKey(event)) return
    if (
      editSaving.value ||
      (!editText.value.trim() && editAttachments.value.length === 0 && !editTextRestricted.value)
    )
      return
    const retained = draft.retain()
    const state = retained.state
    const sourceMessage = props.message
    const sourceKey = logicalKey(sourceMessage)
    const ownsTarget = captureTarget()
    const sourceRowRevision = rowRevision
    const sourceTab = messageTab.value
    const targetIdx = props.messageIdx
    const targetLocator = sourceMessage.locator ? { ...sourceMessage.locator } : null
    const targetTurnIndex = sourceMessage.turnIndex
    const targetUserPosition = sourceMessage.userPosition
    const targetLatestBranch = sourceMessage.latestBranch
    const capturedAttachments = state.editAttachments.map((item) => ({ ...item }))
    const capturedText = state.editText
    const capturedSource = Array.isArray(state.editSourceContent)
      ? snapshotContent(state.editSourceContent)
      : state.editSourceContent
    const viewIsCurrent = () =>
      alive &&
      ownsTarget() &&
      rowRevision === sourceRowRevision &&
      (sourceKey != null
        ? logicalKey(props.message) === sourceKey
        : props.message === sourceMessage)
    const resolveEditIndex = () => {
      if (targetIdx == null) return targetIdx
      const msgs = chat?.messagesByTab?.[sourceTab]
      if (!Array.isArray(msgs)) return targetIdx
      const atIndex = msgs[targetIdx]
      if (atIndex && logicalKey(atIndex) === sourceKey) return targetIdx
      if (targetLocator && targetLocator.eventId != null) {
        for (let i = 0; i < msgs.length; i++) {
          const row = msgs[i]
          if (
            row?.role === "user" &&
            row.locator &&
            row.locator.eventId === targetLocator.eventId &&
            row.locator.turnIndex === targetLocator.turnIndex &&
            row.locator.branchId === targetLocator.branchId
          )
            return i
        }
      }
      return -1
    }
    state.editSaving = true
    state.editError = ""
    try {
      const newContent = await buildEditedMessageParts(
        capturedSource,
        capturedText,
        capturedAttachments,
        { saveFile: saverFor?.(sourceTab) },
      )
      if (!viewIsCurrent()) return
      const index = resolveEditIndex()
      if (index == null || index < 0) return
      const operation = chat.editMessage(index, newContent, {
        turnIndex: targetTurnIndex,
        userPosition: targetUserPosition,
        latestBranch: targetLatestBranch,
        locator: targetLocator,
        attachments: capturedAttachments,
        tabId: sourceTab,
      })
      await nextTick()
      if (ownsTarget() && chat.branchOperationByTab[sourceTab]) state.editing = false
      const result = await operation
      if (!ownsTarget() || result?.superseded) return
      if (result?.ok) {
        state.editing = false
        state.editText = ""
        state.editAttachments = []
        state.editSourceContent = null
        state.editTextRestricted = false
        return
      }
      state.editing = true
      state.editError =
        result?.error || chat.branchOperationErrorByTab[sourceTab] || "Failed to start edit"
      await nextTick()
      if (viewIsCurrent()) editTextareaEl.value?.focus()
    } catch (err) {
      if (viewIsCurrent()) {
        state.editing = true
        state.editError = apiErrorDetail(err)
      }
    } finally {
      state.editSaving = false
      retained.release()
    }
  }

  async function regenerate(event) {
    if (isComposingKey(event)) return
    // Pass the clicked message's turnIndex so the backend regenerates at THIS
    // turn (creates a new branch under the current subtree) rather than silently
    // retargeting the conversation tail. Falls back to the legacy tail-regen
    // path when the message lacks a turn_index (e.g. pre-v2 sessions).
    const sourceTab = messageTab.value
    const tIdx = props.message?.turnIndex
    const opts = tIdx != null ? { turnIndex: tIdx, tabId: sourceTab } : { tabId: sourceTab }
    return await chat.regenerateLastResponse(opts)
  }

  // ── Branch navigator ──
  //
  // User-side <x/N>: walks distinct user_message contents (edits).
  // Assistant-side <x/N>: walks regens within the current user content.
  // The two are independent — a turn can have neither, either, or both.

  const hasUserGroups = computed(
    () =>
      props.message.branchAnchor === "user" &&
      typeof props.message.userGroupCount === "number" &&
      props.message.userGroupCount > 1,
  )
  const hasPrevUserGroup = computed(
    () => hasUserGroups.value && (props.message.currentUserGroupIdx ?? 0) > 0,
  )
  const hasNextUserGroup = computed(
    () =>
      hasUserGroups.value &&
      (props.message.currentUserGroupIdx ?? 0) < props.message.userGroupCount - 1,
  )

  function _switchUserGroup(delta) {
    if (branchOperationBusy.value) return
    const idx = props.message.currentUserGroupIdx ?? 0
    const target = idx + delta
    const groups = props.message.userGroupBranches || []
    if (target < 0 || target >= groups.length) return
    chat.selectBranch(props.message.turnIndex, groups[target], messageTab.value)
  }
  function goToPrevUserGroup() {
    if (hasPrevUserGroup.value) _switchUserGroup(-1)
  }
  function goToNextUserGroup() {
    if (hasNextUserGroup.value) _switchUserGroup(1)
  }

  const hasAssistantBranches = computed(
    () =>
      props.message.branchAnchor === "assistant" &&
      typeof props.message.assistantBranchCount === "number" &&
      props.message.assistantBranchCount > 1,
  )
  const hasPrevAssistantBranch = computed(
    () => hasAssistantBranches.value && (props.message.currentAssistantIdx ?? 0) > 0,
  )
  const hasNextAssistantBranch = computed(
    () =>
      hasAssistantBranches.value &&
      (props.message.currentAssistantIdx ?? 0) < props.message.assistantBranchCount - 1,
  )

  function _switchAssistantBranch(delta) {
    if (branchOperationBusy.value) return
    const idx = props.message.currentAssistantIdx ?? 0
    const target = idx + delta
    const branches = props.message.assistantBranches || []
    if (target < 0 || target >= branches.length) return
    chat.selectBranch(props.message.turnIndex, branches[target], messageTab.value)
  }
  function goToPrevAssistantBranch() {
    if (hasPrevAssistantBranch.value) _switchAssistantBranch(-1)
  }
  function goToNextAssistantBranch() {
    if (hasNextAssistantBranch.value) _switchAssistantBranch(1)
  }

  return {
    editing,
    editText,
    editAttachments,
    editSourceContent,
    editTextRestricted,
    editTextareaEl,
    editImageInputEl,
    editFileInputEl,
    editSaving,
    editError,
    branchOperation,
    branchOperationBusy,
    branchOperationError,
    branchOperationPhase,
    ownsBranchOperation,
    copied,
    copyMessage,
    copyAssistantText,
    wholeAnswer,
    startEdit,
    cancelEdit,
    onEditFileChange,
    replaceEditAttachment,
    removeEditAttachment,
    confirmEdit,
    regenerate,
    hasUserGroups,
    hasPrevUserGroup,
    hasNextUserGroup,
    goToPrevUserGroup,
    goToNextUserGroup,
    hasAssistantBranches,
    hasPrevAssistantBranch,
    hasNextAssistantBranch,
    goToPrevAssistantBranch,
    goToNextAssistantBranch,
  }
}
