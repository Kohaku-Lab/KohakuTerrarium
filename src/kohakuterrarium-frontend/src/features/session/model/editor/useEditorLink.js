/**
 * Joins a session with VS Code's own editor around the page: messages tell of the file open
 * there, lines asked about there go into the draft, files named in the chat open there, and
 * the lines creatures changed are marked there and taken back from there.
 */

import { computed, onBeforeUnmount, shallowReactive, watch } from "vue"
import { ElMessage } from "element-plus"

import { quoteText } from "@/features/canvas/pointing/fileReference"
import { useEditorStore } from "@/features/editor/store/editor"
import { useFileMarks } from "@/features/session/model/changes/fileMarks"
import { useSettled } from "@/features/session/model/changes/useSettled"
import { THIS_SERVER } from "@/features/session/model/files/filesAt"
import { useAskAbout } from "@/features/session/model/files/reference/useAskAbout"
import { fullPath, pathKey } from "@/features/session/touch/files/changes"
import { askEditor, onEditor, tellEditor } from "@/platform/desktop/vscode/editor"
import { focusAgain } from "@/platform/desktop/vscode/focusAgain"
import { editorAsk, editorFile } from "@/platform/desktop/vscode/inbox"
import { besideEditor } from "@/platform/hosts/besideEditor"
import { useI18n } from "@/platform/i18n/i18n"

const keyOf = (path) => pathKey(fullPath("", path))

/** The lines of `file`, as many as a reference keeps. */
const quoteOf = ({ lines, text }) => quoteText(text, 1, lines[1] - lines[0] + 1)

export function useEditorLink(ctx) {
  if (!besideEditor()) return
  const { t } = useI18n()
  const about = useAskAbout(ctx)
  const marks = useFileMarks(ctx)
  const pageEditor = useEditorStore()
  const owner = {}
  // By path key: the texts of files open in VS Code that creatures changed.
  const texts = shallowReactive(new Map())

  watch(
    editorFile,
    (file) =>
      ctx.viewing.show(
        owner,
        file && { ...file, machine: THIS_SERVER, quote: () => quoteOf(file) },
      ),
    { immediate: true },
  )

  // What was asked before a session was there goes to the first one that is.
  watch(
    () => ctx.focused.value && editorAsk.value,
    (asked) => {
      if (!asked) return
      editorAsk.value = null
      const { file, say } = asked
      const said = { ...file, machine: THIS_SERVER, ...(file.lines ? quoteOf(file) : {}) }
      if (!say) return void askAndStay(said)
      const words = t(`reference.${say.what}Said`)
      void about.say(said, say.about ? `${words}\n${say.about}` : words)
    },
    { immediate: true, flush: "post" },
  )

  async function askAndStay(said) {
    const column = await about.ask(said)
    focusAgain(() => column.actions.value?.focus())
  }

  const stops = [
    onEditor("text", (file) => ctx.focused.value && texts.set(keyOf(file.path), file)),
    onEditor("undo", ({ path, id }) => ctx.focused.value && void undo(path, id)),
  ]

  const marksIn = ({ path, text, saved }) =>
    marks.marksIn({ path, node: THIS_SERVER, text, saved: saved ?? text })

  const found = computed(() =>
    [...texts.values()].map((file) => ({
      path: file.path,
      version: file.version,
      marks: marksIn(file).map(({ id, from, to, item, before }) => ({
        id,
        from,
        to,
        by: item.change.by || item.creature,
        before: before || "",
      })),
    })),
  )
  watch(found, (files) => ctx.focused.value && files.forEach((file) => tellEditor("marks", file)))

  watch(
    () => [ctx.focused.value, marks.paths.value],
    ([focused, paths]) => {
      if (!focused) return
      for (const key of texts.keys())
        if (!paths.some((path) => keyOf(path) === key)) texts.delete(key)
      tellEditor("watch", { paths })
    },
    { immediate: true },
  )
  void marks.refresh()
  useSettled(ctx.chat, marks.refresh)

  /** Take the change `id` in the file at `path` back, also in a text that is not saved. */
  async function undo(path, id) {
    const file = texts.get(keyOf(path))
    const mark = file && marksIn(file).find((one) => one.id === id)
    if (!mark) return
    const { change, call, creature } = mark.item
    const editor = {
      openFilePaths: [path],
      openFiles: {
        [path]: {
          dirty: file.unsaved,
          node: THIS_SERVER,
          revision: file.version,
          content: file.text,
        },
      },
      afterUndo: (open, kept) =>
        kept?.text != null &&
        askEditor("put-text", { path: open, was: file.text, text: kept.text }),
      closeFile() {},
      refreshTree: () => pageEditor.refreshTree(),
    }
    try {
      const { refused } = await ctx.undo.run(creature, [{ change, call, only: [mark.n] }], {
        editor,
      })
      const [first] = refused
      if (first) ElMessage.warning(t(`change.why.${first.reason}`, { n: refused.length }))
      const open = pageEditor.openFilePaths.find((one) => keyOf(one) === keyOf(path))
      if (open) await pageEditor.syncFromDisk(open)
    } catch (err) {
      ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
    }
  }

  onBeforeUnmount(() => {
    for (const stop of stops) stop()
    ctx.viewing.show(owner, null)
  })
}
