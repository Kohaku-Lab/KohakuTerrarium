/**
 * What the canvas view does, whatever frame it has: which entry and version is
 * open, its source and comparison, its menus, and copy, download and restore.
 * `viewer` is a ref for the component that draws the entry. `menu` is the open
 * list: "entries", "versions", "more" or "". While `pointing`, the user chooses a
 * place in the open pearl, which goes into the draft to the creature that made it.
 */

import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { canGive, givePearl } from "@/features/canvas/giving/giveCopy"
import { pointingAttachment } from "@/features/files/reference/pointing"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { canvasPicture } from "@/features/session/model/canvas/conversationFiles"
import { artifactFileName, artifactViewer } from "@/features/session/model/widgets/widgetData"
import { copyImage, copyText, saveBlob } from "@/platform/clipboard/clipboardMedia"
import { inPhoneApp } from "@/platform/device/phoneApp"
import { useI18n } from "@/platform/i18n/i18n"
import { pearlFile } from "@/features/canvas/store/pearlFile"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { askLesson } from "@/features/pointing/lessons/lessons"
import { useLesson } from "@/features/pointing/lessons/useLesson"
import { did } from "@/features/pointing/pointing"
import { isSessionBusy } from "@/state/sessions/members/creatures"
import { filesAPI } from "@/platform/api/api"

export function useCanvasView() {
  const canvas = useSessionCanvas()
  // The session around it; none for a pearl on a page of its own.
  const { ctx } = canvas
  const { t } = useI18n()

  const viewer = ref(null)
  const menu = ref("")
  const source = ref(false)
  const comparing = ref(false)
  const restoring = ref(false)

  const active = computed(() => canvas.active.value)
  const version = computed(() => canvas.version.value)
  const older = computed(() => !!version.value && version.value !== active.value.pearl.latest)
  const isPage = computed(
    () => active.value?.pearl?.kind === "page" || active.value?.local?.type === "html",
  )
  const editing = computed(
    () => !!active.value?.pearl && !older.value && !!canvas.pearls.drafts[active.value.key],
  )
  const canEdit = computed(
    () =>
      ["page", "doc", "code"].includes(active.value?.pearl?.kind) &&
      !older.value &&
      !editing.value &&
      canvas.canRestore(active.value.pearl),
  )
  const hasSource = computed(
    () =>
      !editing.value &&
      (isPage.value ||
        active.value?.pearl?.kind === "doc" ||
        active.value?.local?.type === "markdown") &&
      !(comparing.value && older.value && active.value?.pearl?.kind !== "page"),
  )
  // Whether it shows a text, which has a size of its own; a page and a picture have none.
  const hasText = computed(() => {
    const { pearl, draft, local } = active.value || {}
    if (editing.value || (hasSource.value && source.value) || (draft && !pearl)) return true
    if (pearl) return ["doc", "code"].includes(pearl.kind)
    return !!local && ["markdown", "code"].includes(artifactViewer(local))
  })
  const canPoint = computed(
    () =>
      !!ctx &&
      !!active.value?.pearl &&
      active.value.pearl.kind !== "video" &&
      !editing.value &&
      !(comparing.value && older.value) &&
      canvas.isLive.value,
  )
  useLesson("canvas", { busy: () => !canPoint.value || isSessionBusy(ctx.chat) })
  const pointing = ref(false)
  const pointsAt = computed(() =>
    source.value || active.value?.pearl?.kind === "code" ? "lines" : active.value?.pearl?.kind,
  )
  const sourceLabel = computed(() => t(source.value ? "pearl.preview" : "pearl.source"))

  // What is open stays open when a newer pearl arrives above it in the list.
  watch(
    () => [canvas.settled.value, active.value?.key],
    ([settled, key]) => {
      if (settled && key && key !== canvas.pearls.activeKey) canvas.select(key)
    },
    { immediate: true },
  )
  watch(
    () => active.value?.key,
    () => {
      source.value = false
      comparing.value = false
    },
  )
  watch(older, (now) => {
    if (!now) comparing.value = false
  })

  watch(
    [() => active.value?.key, () => version.value?.version_id, source, canPoint],
    () => (pointing.value = false),
  )
  function onEscape(event) {
    if (event.key !== "Escape" || !pointing.value) return
    event.preventDefault()
    event.stopImmediatePropagation()
    pointing.value = false
  }
  onMounted(() => window.addEventListener("keydown", onEscape, true))
  onBeforeUnmount(() => window.removeEventListener("keydown", onEscape, true))

  function togglePointing() {
    menu.value = ""
    pointing.value = !pointing.value && canPoint.value
  }

  /** Put the place into the draft of the conversation with the maker, which is opened for it. */
  async function pointed(found) {
    pointing.value = false
    if (!found) return
    const { pearl } = active.value
    const { chat } = ctx
    const tab = canvas.tabOf(pearl.creature)
    const beside = chat.secondTab === tab
    if (!beside && chat.activeTab !== tab) chat.openTab(tab)
    const column = beside ? ctx.secondColumn : ctx.column
    const attachment = pointingAttachment(pearl, version.value, found, t)
    column.attachments.value = [...column.attachments.value, attachment]
    did("canvas.page")
    await nextTick()
    if (!ctx.phone.value) column.actions.value?.focus()
  }

  const actions = computed(() => {
    const entry = active.value
    if (!entry || entry.draft || entry.local?.type === "widget" || entry.local?.type === "ktui")
      return []
    const running = isPage.value && !editing.value && !source.value && !comparing.value
    return [
      running && { id: "reload", icon: "i-carbon-renew", label: t("pearl.reload") },
      running && { id: "fullscreen", icon: "i-carbon-maximize", label: t("pearl.fullscreen") },
      running &&
        !inPhoneApp() && { id: "openInTab", icon: "i-carbon-new-tab", label: t("pearl.newTab") },
      { id: "download", icon: "i-carbon-download", label: t("pearl.download") },
      !!entry.pearl &&
        canvas.isLive.value && {
          id: "saveToFolder",
          icon: "i-carbon-folder-add",
          label: t("pearl.saveToFolder"),
        },
      entry.pearl?.kind !== "video" && {
        id: "copy",
        icon: "i-carbon-copy",
        label: t("pearl.copy"),
      },
      !!entry.pearl && { id: "lesson", icon: "i-carbon-idea", label: t("lesson.show") },
      !!entry.pearl && canGive() && { id: "give", icon: "i-carbon-share", label: t("give.action") },
      !!entry.pearl &&
        (canvas.isLive.value || !!canvas.alone) && {
          id: "delete",
          icon: "i-carbon-trash-can",
          label: t("common.delete"),
          red: true,
        },
    ].filter(Boolean)
  })
  const lists = computed(() => ({
    kind: menu.value,
    entries: canvas.entries.value,
    active: active.value,
    version: version.value,
    actions: actions.value,
  }))

  const listEvents = {
    entry: (entry) => pick(entry.key),
    version: (item) => pick(active.value.key, item.version_id),
    remove: (entry) => {
      canvas.locals.dismissArtifact(entry.local.id)
      if (!canvas.entries.value.length) menu.value = ""
    },
    action: run,
  }

  function toggle(name) {
    menu.value = menu.value === name ? "" : name
  }

  function toggleSource() {
    source.value = !source.value
  }

  function pick(key, versionId = "") {
    menu.value = ""
    canvas.select(key, versionId)
  }

  async function run(id) {
    menu.value = ""
    if (id === "source") return toggleSource()
    if (id === "point") return togglePointing()
    if (id === "reload" || id === "fullscreen" || id === "openInTab") return viewer.value?.[id]?.()
    if (id === "copy") {
      const copied = await copy().then(
        () => true,
        () => false,
      )
      return copied ? ElMessage.success(t("pearl.copied")) : ElMessage.error(t("pearl.copyFailed"))
    }
    if (id === "saveToFolder") return saveToFolder()
    if (id === "alone") return canvas.openAlone(active.value.pearl)
    if (id === "session") return canvas.alone.openSession()
    if (id === "delete") return remove(active.value.pearl)
    if (id === "lesson") return askLesson("canvas", t)
    if (id === "give") return give(active.value.pearl)
    try {
      await download()
    } catch (error) {
      ElMessage.error(t("pearl.loadFailed", { error: error?.message || String(error) }))
    }
  }

  /** Give another person a copy of `pearl`, which is reached by the names it is saved under. */
  function give({ scope, pearl_id: pearl, title }) {
    givePearl(title || t("pearl.name"), async () =>
      scope.pearl ? scope : { ...(await pearlsAPI.savedAs(scope)), pearl },
    )
  }

  /** Why something about `pearl` failed, for a sentence that says what did. */
  function why(error, pearl) {
    const machine = canvas.awayFrom(pearl)
    if (machine) return t("machine.away", { machine })
    if (error?.response?.status === 423) return t("pearl.held")
    return error?.response?.data?.detail || error?.message || String(error)
  }

  /** Start to change the text of the open pearl. */
  async function edit() {
    const { key, scope, pearl_id, latest, kind, title } = active.value.pearl
    try {
      const { text, html } = await pearlsAPI.version(scope, pearl_id, latest.version_id)
      if (!canvas.pearls.drafts[key])
        canvas.pearls.setDraft(key, {
          basedOn: latest.version_id,
          kind,
          title,
          content: text ?? html,
        })
    } catch (error) {
      ElMessage.error(t("pearl.loadFailed", { error: why(error, active.value.pearl) }))
    }
  }

  function pearlBlob() {
    const { scope, pearl_id } = active.value.pearl
    return pearlsAPI.blob(scope, pearl_id, version.value.version_id)
  }

  /** The open version as a file, with the pictures a page takes from the folder. */
  function openFile(pearl) {
    const from = canvas.filesScope?.() || pearl.scope
    return pearlFile(pearl, version.value, { from, shown: viewer.value?.pictures?.() })
  }

  async function download() {
    const { pearl, local } = active.value
    if (pearl) {
      const { name, blob } = await openFile(pearl)
      return saveBlob(blob, name)
    }
    const blob =
      local.type === "image"
        ? await (await fetch(canvasPicture(ctx, local))).blob()
        : new Blob([local.content], { type: "text/plain" })
    saveBlob(blob, artifactFileName(local))
  }

  /** Save the open version as a new file in the working folder of its creature. */
  async function saveToFolder() {
    const { pearl } = active.value
    try {
      const { name, blob } = await openFile(pearl)
      const { path } = await filesAPI.saveNew(canvas.filesScope?.() || pearl.scope, name, blob)
      ElMessage.success(t("pearl.savedAs", { path }))
    } catch (error) {
      ElMessage.error(t("pearl.saveFailed", { error: why(error, pearl) }))
    }
  }

  /** Delete `pearl`, for some seconds with a way back; a place in it that the user pointed at goes too. */
  async function remove(pearl) {
    const { deletePearl } = await import("@/features/canvas/everywhere/deletePearl")
    const { pearls } = canvas
    pearls.hide(pearl.key)
    deletePearl(t, pearl, {
      back: () => pearls.unhide(pearl.key),
      onUndo: () => canvas.select(pearl.key),
      async remove() {
        const done = await pearls.remove(pearl)
        pearls.unhide(pearl.key)
        for (const column of [ctx?.column, ctx?.secondColumn]) {
          const kept = column?.attachments.value.filter((one) => one.pearlKey !== pearl.key)
          if (kept) column.attachments.value = kept
        }
        return done
      },
    })
  }

  async function copy() {
    const { pearl, local } = active.value
    if (pearl?.kind === "image") return copyImage(pearlBlob())
    if (pearl) return copyText(pearlBlob().then((blob) => blob.text()))
    if (local.type === "image")
      return copyImage(fetch(canvasPicture(ctx, local)).then((response) => response.blob()))
    return copyText(local.content)
  }

  /** Make the open version the newest one; a text waits as a draft while its machine is away. */
  async function restore() {
    const { pearl } = active.value
    const { version_id: id, title } = version.value
    restoring.value = true
    try {
      const machine = canvas.awayFrom(pearl)
      if (machine && ["doc", "code"].includes(pearl.kind)) {
        const { text } = await pearlsAPI.version(pearl.scope, pearl.pearl_id, id)
        const basedOn = pearl.latest.version_id
        const { kind } = pearl
        canvas.pearls.setDraft(pearl.key, { basedOn, kind, title, content: text, waits: true })
        // A phone has no editor that says it.
        if (canvas.phone.value) ElMessage.info(t("pearl.waits", { machine }))
        canvas.select(pearl.key)
      } else await canvas.pearls.restore(pearl, id)
    } catch (error) {
      ElMessage.error(t("pearl.restoreFailed", { error: why(error, pearl) }))
    } finally {
      restoring.value = false
    }
  }

  return {
    canvas,
    viewer,
    menu,
    source,
    comparing,
    restoring,
    active,
    version,
    older,
    editing,
    canEdit,
    edit,
    canPoint,
    pointing,
    pointsAt,
    togglePointing,
    pointed,
    hasSource,
    hasText,
    sourceLabel,
    actions,
    lists,
    listEvents,
    toggle,
    toggleSource,
    run,
    restore,
  }
}
