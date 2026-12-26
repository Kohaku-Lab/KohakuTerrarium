/**
 * Composer state and actions of the v2 chat column: the draft (persisted
 * per conversation), attachments,
 * the slash-command menu, and sending — slash commands, inline command
 * results, compact, clear and confirm flows — through the chat store.
 *
 * `chat` is the scoped chat store; `tabKey` and `instance` are refs;
 * `attachments` is a ref of the open conversation's, `filesOf(tab)` that of another one; `onSent()`
 * runs once a message leaves (the column follows the reply). `pages` are the
 * places that commands of the slash menu open ({name: open}). `answering` keeps
 * the message each draft answers (`of(tab)`, `drop(tab)`, `set(tab, answered)`): a row of a
 * channel, or for a creature what the message carries of it.
 * `viewing` is the session's open file (`viewing.said(tab)`). `writeTo()` gives what the empty
 * box says where the page has words of its own, `toldAs()` the step of a guide that a sent message ends.
 */

import { ElMessage, ElMessageBox } from "element-plus"
import { computed, nextTick, onScopeDispose, ref, watch } from "vue"

import { pointedFile } from "@/features/files/reference/fileReference"
import { useSlashMenu } from "@/features/session/chat/slash/useSlashMenu"
import { guestOfTab, hasCreatureTab } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { talksWith } from "@/features/voice/conversation/talking"
import { withSpoken } from "@/features/voice/hearing/withSpoken"
import { whatIsRead } from "@/features/voice/prefs"
import { awaitAnswer, noteStopped } from "@/features/voice/reading/awaited"
import { canRead, stopReading } from "@/features/voice/reading/reader"
import { useSideConversation } from "@/features/chat/subagent/useSideConversation"
import { _parseSlashCommand } from "@/features/chat/store/chat"
import { partOfQuote, splitAnswered } from "@/state/message/answered"
import { runsAsCommand } from "@/features/chat/store/commandResults"
import { forgetUnsure, placeIn } from "@/features/chat/store/sending/sentAgain"
import { useConversationsStore } from "@/state/sessions/conversations"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { baseName } from "@/features/files/languageOf"
import { terrariumAPI } from "@/platform/api/api"
import { attachmentSaver } from "@/features/chat/composer/attachmentSaver"
import {
  attachmentErrorText,
  buildMessageParts,
  contentToEditableDraft,
  namePastedFile,
  unsentFileText,
} from "@/features/chat/composer/chatAttachments"
import { did } from "@/features/pointing/pointing"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { changeDraftOf, changedDraft, draftKeyFor } from "@/features/chat/composer/drafts"
import { useI18n } from "@/platform/i18n/i18n"
import { isProjectMovePendingError, PROJECT_MOVE_HINT } from "@/state/sessions/projects/projectMove"

const errorText = (err) => err?.response?.data?.detail || err?.message || String(err)

export function useComposerSend({
  chat,
  tabKey,
  instance,
  attachments = ref([]),
  filesOf = () => attachments,
  movePending = ref(false),
  pages = {},
  answering = null,
  viewing = null,
  named = null,
  writeTo = () => "",
  toldAs = () => "session.say",
  onSent,
}) {
  const { t } = useI18n()
  const v2t = useV2T()
  const inputText = ref("")
  const submitInFlight = ref(false)
  const composerEl = ref(null)
  const sideConversation = useSideConversation({ chat, tabKey })

  // Commands are a creature's; in a channel "/" is text.
  const commandTab = computed(() => (tabKey.value?.startsWith("ch:") ? null : tabKey.value))
  const slash = useSlashMenu({
    chat,
    inputText,
    tabKey: commandTab,
    pages,
    // A page may show another conversation, so the emptied draft is saved first.
    onPage: () => persistDraft(),
  })

  const instanceKey = () => instance.value?.id || chat._instanceId || ""
  const ownerKey = () => chat.creatureIdsByTab?.[tabKey.value] || ""
  const draftKey = () => draftKeyFor(instanceKey(), tabKey.value)
  // What was typed while the session was still loading goes on in the conversation that opens,
  // and is sent there when Send was pressed already.
  let sendOnceOpen = false
  function restoreDraft([key, session], [before, sessionBefore] = []) {
    const early = !before && (!sessionBefore || sessionBefore === session) ? inputText.value : ""
    const saved = (key && readLocalPref(key)) || ""
    inputText.value = saved && early ? `${saved}\n${early}` : saved || early
    if (early) persistDraft()
    nextTick(() => composerEl.value?.resize?.())
    if (!key || !sendOnceOpen) return
    sendOnceOpen = false
    // An older draft that comes back is looked at first.
    if (early && !saved) void nextTick(send)
  }
  function persistDraft() {
    const key = draftKey()
    if (key) writeLocalPref(key, inputText.value || null)
  }
  watch([draftKey, instanceKey, ownerKey], restoreDraft, { immediate: true })
  // At once, so that text never lands in the draft of a conversation that opens in the same moment.
  watch(
    inputText,
    (text) => {
      persistDraft()
      if (!text && !attachments.value.length) forgetUnsure(placeIn(chat, tabKey.value))
    },
    { flush: "sync" },
  )

  const processing = computed(() => {
    if (!tabKey.value?.startsWith("ch:") && _parseSlashCommand(inputText.value)?.command === "btw")
      return false
    return tabKey.value ? !!chat.processingByTab[tabKey.value] : false
  })
  // The open conversation is with an agent outside KT: no model or context to show.
  const guest = computed(() => guestOfTab(instance.value, tabKey.value, chat._rootSourceName))
  // The creature of the open conversation was in the session and is not any more.
  const met = new Set()
  const gone = ref(false)
  watch(
    [tabKey, () => instance.value?.creatures],
    ([tab, creatures]) => {
      const here = hasCreatureTab(instance.value, tab, chat._rootSourceName)
      const key = `${instanceKey()}/${tab}`
      if (here) met.add(key)
      gone.value = !here && !!creatures?.length && met.has(key)
    },
    { immediate: true },
  )
  const placeholder = computed(() => {
    const tab = tabKey.value
    if (!tab) return t("chat.selectTab")
    if (tab.startsWith("ch:")) return t("chat.sendToChannel", { channel: tab.slice(3) })
    if (gone.value) return t("chat.creatureGone", { name: tab })
    if (guest.value) return t("guests.placeholder", { name: tab })
    const pointing = attachments.value.find((one) => one.kind === "pointing")
    if (pointing) return t(pointedFile(pointing.existingPart) ? "reference.ask" : "pearl.point.ask")
    const machine = chat.machineAwayAt(tab)
    if (machine && chat.isUnreadAt?.(tab)) return t("machine.composerUnread")
    if (machine) return t("machine.composer", { machine })
    return writeTo() || t(named ? "reference.placeholder" : "chat.messagePlaceholder")
  })
  const labels = computed(() => ({
    attach: t("touch.attach.title"),
    attachFile: t("chat.attachFile"),
    attachImage: t("chat.attachImage"),
    clear: t("chat.clearContext"),
    compact: t("chat.compactContext"),
    message: placeholder.value,
    moreActions: t("chat.moreActions"),
    removeAttachment: v2t("composer.remove"),
    send: t("chat.sendMessage"),
    stop: t("chat.stopGeneration"),
  }))

  function onInputChanged() {
    chat.markSlashTarget(tabKey.value, null)
  }

  const onAttachmentError = (error) => ElMessage.error(attachmentErrorText(error, t))

  const sessionTarget = () => chat._instanceGraphId || chat._instanceId

  async function surfaceCommandResult(response, target = null) {
    if (!response) return
    const asks = response.data?.type === "confirm" && !response.error
    if (target?.inline && !asks) {
      chat.addCommandResult(target.tabKey, target.commandText, response, target.resultContext)
      return
    }
    if (response.error) {
      ElMessage.error(response.error)
      return
    }
    const payload = response.data
    if (payload?.type === "side_conversation") {
      sideConversation.open(payload, target)
      return
    }
    if (payload?.type === "notify" && payload.message) {
      ;(ElMessage[payload.level || "info"] || ElMessage.info)(payload.message)
      return
    }
    if (payload?.type === "confirm" && payload.message && payload.action) {
      try {
        await ElMessageBox.confirm(payload.message, response.output || payload.action, {
          type: "warning",
          confirmButtonText: t("common.confirm"),
          cancelButtonText: t("common.cancel"),
        })
      } catch {
        if (target?.inline) chat.releaseCommandResultContext(target.tabKey, target.resultContext)
        return
      }
      const sid = target?.sessionId || sessionTarget()
      const tab = target?.creatureId || tabKey.value || "root"
      const confirmed = await terrariumAPI.executeCreatureCommand(
        sid,
        tab,
        payload.action,
        payload.action_args || "",
      )
      await surfaceCommandResult(confirmed, { ...target, sessionId: sid, creatureId: tab })
      return
    }
    if (response.output) ElMessage({ message: response.output, type: "info" })
  }

  let mounted = true
  onScopeDispose(() => (mounted = false))
  watch(
    changedDraft,
    ({ key, text }) => {
      if (key !== draftKey()) return
      inputText.value = text
      nextTick(() => composerEl.value?.resize?.())
    },
    { flush: "sync" },
  )
  /** Change the draft of conversation `tab`, open or not. */
  function changeDraft(tab, change) {
    const key = draftKeyFor(instanceKey(), tab)
    const current = mounted && tabKey.value === tab ? inputText.value : undefined
    if (key) changeDraftOf(key, change, current)
    else if (tabKey.value === tab) inputText.value = change(inputText.value)
  }

  /** Take what was sent out of its draft; what was added since stays. */
  function takeSent({ tab, text, files, answered }) {
    changeDraft(tab, (draft) =>
      draft.startsWith(text) ? draft.slice(text.length).trimStart() : draft,
    )
    const added = filesOf(tab)
    added.value = added.value.filter((one) => !files.includes(one))
    if (answered && answering.of(tab) === answered) answering.drop(tab)
  }

  /** Put a message that did not go out back into its draft, over what was typed since. */
  function giveBack({ tab, text, files, answered }) {
    if (answered && !answering.of(tab)) answering.set(tab, answered)
    changeDraft(tab, (draft) => (draft ? `${text}\n${draft}` : text))
    const added = filesOf(tab)
    added.value = [...files, ...added.value]
  }

  /** Add the content of a message that was taken back to the draft of its conversation. */
  function takeBack(tab, content) {
    const { quote, rest } = splitAnswered(content)
    if (quote && !answering?.of(tab)) answering?.set(tab, quote)
    const { text, attachments: files } = contentToEditableDraft(rest)
    const added = filesOf(tab)
    if (files.length) added.value = [...added.value, ...files]
    if (!text) return
    changeDraft(tab, (draft) =>
      draft ? `${draft}${draft.endsWith("\n") ? "" : "\n"}${text}` : text,
    )
    if (tabKey.value === tab) onInputChanged()
  }

  /** What the user may say here: the creatures, channels, the project and the open file. */
  function spokenOf() {
    const { creatures = [], channels = [], name = "", pwd = "" } = instance.value || {}
    const folder = creatures.find((one) => one.name === guestlessTab())?.pwd || pwd || ""
    const file = viewing?.file?.value?.path || ""
    const named = [...creatures, ...channels].map((one) => one?.name || one)
    return { names: [baseName(file), ...named, baseName(folder), name].filter(Boolean), folder }
  }
  const guestlessTab = () => creatureNameFor(tabKey.value || "", chat._rootSourceName)

  // The drafts with words that were spoken, by key.
  const spoken = new Set()
  watch(inputText, (text) => !text.trim() && spoken.delete(draftKey()), { flush: "sync" })

  /**
   * Put the spoken `text` into the draft under `key`, at the cursor when it is the open one.
   * `again(words)` puts other words in its place while it `stands`, and says whether it could.
   */
  function writeSpoken(key, text) {
    const open = mounted && key === draftKey()
    const box = open ? composerEl.value?.textarea : null
    let before = null
    let at = null
    let after = ""
    function put(words) {
      changeDraftOf(
        key,
        (draft) => {
          before ??= draft
          at ??= box ? [box.selectionStart, box.selectionEnd] : [draft.length, draft.length]
          const made = withSpoken(before, words, at)
          after = made.text
          if (box) nextTick(() => box.setSelectionRange(made.end, made.end))
          return after
        },
        mounted && key === draftKey() ? inputText.value : undefined,
      )
      spoken.add(key)
      if (open) onInputChanged()
    }
    put(text)
    const stands = () => key === draftKey() && inputText.value === after
    const undo = () => {
      if (!stands()) return
      changeDraftOf(key, () => before, after)
      if (!before.trim()) spoken.delete(key)
    }
    const again = (words) => stands() && (put(words), true)
    return { stands, undo, again }
  }

  // The open file goes with what is said to a creature of KT, and that its answer is heard.
  const said = (tab, isSpoken = false) =>
    tab.startsWith("ch:") || guest.value
      ? {}
      : {
          ...(viewing ? { viewing: viewing.said(tab) } : {}),
          ...(isSpoken ? { listening: true } : {}),
        }

  // Without a connection a message waits for the next one.
  const connects = () =>
    chat._ws?.readyState === WebSocket.OPEN || chat.awaitsFirstConnection || chat.keepsTrying?.()

  const onPartsError = (err) => ElMessage.error(unsentFileText(err, t) || errorText(err))

  /** Send `text` with `files` at once; the draft stays as it is. */
  async function sendBeside(text, files) {
    const tab = tabKey.value
    if (!tab || movePending.value) return
    if (!connects() && !chat.machineMissing) {
      ElMessage.error(v2t("composer.notConnected"))
      return
    }
    try {
      const parts = await buildMessageParts(text, files, { saveFile: attachmentSaver(chat, tab) })
      const pending = chat.send(parts, { tab, beside: true, ...said(tab) })
      onSent?.()
      await pending
    } catch (err) {
      onPartsError(err)
    }
  }

  /** Send what the box holds. `handed` when it was written on another page: that ends no step of a guide. */
  async function send({ handed = false } = {}) {
    if (
      submitInFlight.value ||
      movePending.value ||
      (!inputText.value.trim() && attachments.value.length === 0)
    )
      return
    submitInFlight.value = true
    let holding = true
    const release = () => {
      if (holding) submitInFlight.value = false
      holding = false
    }
    try {
      const sendTab = tabKey.value
      if (!sendTab && !chat._instanceId) {
        sendOnceOpen = true
        return
      }
      if (!sendTab) {
        ElMessage.error(v2t("composer.noTab"))
        return
      }
      if (slash.open.value && slash.entries.value.length) {
        const entry = slash.entries.value[slash.selectedIndex.value] || slash.entries.value[0]
        if (!slash.choose(entry)) return
      }
      const sendText = inputText.value
      const sendAttachments = [...attachments.value]
      const isChannel = sendTab.startsWith("ch:")
      const answered = answering?.of(sendTab)
      const isBtw = !isChannel && _parseSlashCommand(sendText)?.command === "btw"
      if (isBtw && sendAttachments.length) {
        ElMessage.error("/btw accepts text only. Remove attachments first.")
        return
      }
      const sent = { tab: sendTab, text: sendText, files: sendAttachments, answered }
      const generation = chat._instanceGeneration
      const instId = chat._instanceId
      const graphId = chat._instanceGraphId
      const owner = chat.creatureIdsByTab?.[sendTab]
      const sameSession = () =>
        (!owner || chat.creatureIdsByTab[sendTab] === owner) &&
        chat._instanceGeneration === generation &&
        chat._instanceId === instId &&
        chat._instanceGraphId === graphId
      let ownedSlashTarget = chat._slashTargetByTab?.[sendTab]
      const clearOwnedSlashTarget = () => {
        if (chat._slashTargetByTab?.[sendTab] === ownedSlashTarget)
          chat.markSlashTarget(sendTab, null)
      }

      let slashTarget = null
      try {
        slashTarget = await chat.prepareSlashSend(
          {
            key: sendTab,
            creature: sendTab,
            type: isChannel ? "channel" : "creature",
          },
          sendText,
        )
      } catch (err) {
        console.warn("Slash inventory lookup failed; using command fallback:", err)
      }
      if (!sameSession()) return clearOwnedSlashTarget()
      let parts
      try {
        parts = await buildMessageParts(sendText, sendAttachments, {
          saveFile: attachmentSaver(chat, sendTab),
        })
      } catch (err) {
        clearOwnedSlashTarget()
        onPartsError(err)
        return
      }
      if (!sameSession()) return clearOwnedSlashTarget()
      // A command answers nothing: the quote waits for the next message.
      if (slashTarget || isBtw) sent.answered = null
      else if (answered && !isChannel) parts.unshift(partOfQuote(answered))
      chat.markSlashTarget(sendTab, slashTarget)
      ownedSlashTarget = chat._slashTargetByTab?.[sendTab]

      const parsed = isChannel ? null : _parseSlashCommand(parts)
      const inline = !isBtw && runsAsCommand(parsed, slashTarget)
      if (!parsed && slashTarget) clearOwnedSlashTarget()
      const resultContext = inline ? chat.registerCommandResultContext(sendTab) : null
      const target = {
        sessionId: graphId || instId,
        creatureId: sendTab || "root",
        tabKey: sendTab,
        commandText: sendText.trim(),
        inline,
        resultContext,
      }
      const viaHttp = isChannel || inline || isBtw
      if (!viaHttp && !connects() && !chat.machineMissing && !chat.machineAwayAt(sendTab)) {
        if (inline) chat.releaseCommandResultContext(sendTab, resultContext)
        clearOwnedSlashTarget()
        ElMessage.error(v2t("composer.notConnected"))
        return
      }

      let clearedDraft = false
      try {
        if (movePending.value) {
          if (target.inline) chat.releaseCommandResultContext(target.tabKey, target.resultContext)
          clearOwnedSlashTarget()
          return
        }
        if (parsed) slash.noteSent(slashTarget)
        const replyTo = isChannel && (answered?.message_id || answered?.id)
        const heard = !isChannel && !inline && !isBtw && spoken.has(draftKey())
        const talks = talksWith(chat, sendTab)
        if (heard && !talks) awaitAnswer(chat, sendTab)
        const pending = chat.send(parts, {
          tab: sendTab,
          ...(replyTo ? { replyTo } : {}),
          ...said(sendTab, heard && (talks || whatIsRead.value !== "never") && canRead()),
        })
        let outcome = viaHttp ? null : await pending
        if (sameSession()) {
          clearedDraft = true
          takeSent(sent)
          if (!handed) did(toldAs())
        }
        if (!isBtw && tabKey.value === sendTab) onSent?.()
        if (viaHttp) {
          // The next message need not wait for a command that runs a turn.
          release()
          outcome = await pending
        }
        if (outcome?.handled === "command") {
          if (!sameSession()) chat.releaseCommandResultContext(target.tabKey, target.resultContext)
          else await surfaceCommandResult(outcome.result, target)
        } else if (target.inline) {
          chat.releaseCommandResultContext(target.tabKey, target.resultContext)
        }
      } catch (err) {
        if (isProjectMovePendingError(err)) {
          if (target.inline) chat.releaseCommandResultContext(target.tabKey, target.resultContext)
          if (sameSession()) {
            if (clearedDraft) giveBack(sent)
            ElMessage.warning(t(PROJECT_MOVE_HINT))
            void useConversationsStore().fetchAll({ force: true })
          }
          return
        }
        if (isChannel && clearedDraft && sameSession()) giveBack(sent)
        console.error("Command failed:", err)
        if (!sameSession()) {
          chat.releaseCommandResultContext(target.tabKey, target.resultContext)
          return
        }
        if (target.inline)
          chat.addCommandResult(
            target.tabKey,
            target.commandText,
            { error: errorText(err) },
            target.resultContext,
          )
        else
          ElMessage.error(
            v2t(parsed || isBtw ? "composer.commandFailed" : "room.notSent", {
              error: errorText(err),
            }),
          )
      }
    } finally {
      release()
    }
  }

  async function compact() {
    try {
      const response = await terrariumAPI.executeCreatureCommand(
        sessionTarget(),
        tabKey.value || "root",
        "compact",
      )
      await surfaceCommandResult(response)
    } catch (err) {
      ElMessage.error(v2t("composer.compactFailed", { error: errorText(err) }))
    }
  }

  async function clear() {
    try {
      await ElMessageBox.confirm(t("chat.clearConfirm"), t("chat.clearContext"), {
        type: "warning",
        confirmButtonText: t("common.clear"),
        cancelButtonText: t("common.cancel"),
      })
    } catch {
      return
    }
    try {
      const response = await terrariumAPI.executeCreatureCommand(
        sessionTarget(),
        tabKey.value || "root",
        "clear",
        "--force",
      )
      await surfaceCommandResult(response)
    } catch (err) {
      ElMessage.error(v2t("composer.clearFailed", { error: errorText(err) }))
    }
  }

  return {
    sideConversation,
    inputText,
    attachments,
    composerEl,
    processing,
    /** Whether a message is on its way out. */
    sending: submitInFlight,
    placeholder,
    viewing,
    named,
    guest,
    gone,
    labels,
    slash,
    pick: (entry, how) => (slash.choose(entry, how) ? send() : undefined),
    send,
    sendBeside,
    takeBack,
    /** The key of the open conversation's draft, "" without one. */
    draftKey,
    spokenOf,
    writeSpoken,
    /** What the box holds now was spoken. */
    noteSpoken: () => spoken.add(draftKey()),
    compact,
    clear,
    interrupt() {
      noteStopped(chat, tabKey.value)
      if (talksWith(chat, tabKey.value)) stopReading()
      return chat.interrupt(tabKey.value)
    },
    onInputChanged,
    onAttachmentError,
    transformAttachment: namePastedFile,
  }
}
