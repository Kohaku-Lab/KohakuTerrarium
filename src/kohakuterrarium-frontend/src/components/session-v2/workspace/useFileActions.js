import { ElMessage, ElMessageBox } from "element-plus"
import { ref } from "vue"

import { baseName } from "@/components/session-v2/model/workspace/languageOf"
import {
  folderOf,
  isAtOrBelow,
  isFileName,
  joinPath,
} from "@/components/session-v2/model/workspace/filePaths"
import { useV2T } from "@/components/session-v2/model/v2Strings"
import { useEditorStore } from "@/stores/editor"
import { filesAPI } from "@/utils/api"
import { apiErrorDetail } from "@/utils/apiErrors"

/**
 * What a person can do with the files of a tree: create, upload, download,
 * rename and delete. `changed(folder)` follows every change with the folder
 * whose content is new; `pickFiles(folder)` lets the person choose files.
 */
export function useFileActions({ changed, pickFiles }) {
  const t = useV2T()
  const editor = useEditorStore()
  const uploading = ref("")

  /** Menu rows for a tree node; `top` is the folder the tree starts at. */
  function menuItems(node, top) {
    const row = (id, icon, extra) => ({ id, icon, label: t(`ws.file.${id}`), ...extra })
    const inside = [
      row("newFile", "i-carbon-document-add"),
      row("newFolder", "i-carbon-folder-add"),
      row("upload", "i-carbon-upload"),
    ]
    if (node.path === top) return inside
    const own = [
      row("rename", "i-carbon-edit"),
      row("delete", "i-carbon-trash-can", { danger: true }),
    ]
    if (node.type === "directory") return [...inside, { id: "own", divider: true }, ...own]
    return [row("download", "i-carbon-download"), ...own]
  }

  async function askName(title, value = "") {
    try {
      const answer = await ElMessageBox.prompt("", title, {
        inputValue: value,
        inputPlaceholder: t("ws.file.name"),
        inputValidator: (text) => isFileName(text) || t("ws.file.badName"),
        confirmButtonText: t("ws.file.ok"),
        cancelButtonText: t("ws.file.cancel"),
      })
      return answer.value.trim()
    } catch {
      return ""
    }
  }

  async function confirmed(text, title, button) {
    try {
      await ElMessageBox.confirm(text, title, {
        type: "warning",
        confirmButtonText: button,
        cancelButtonText: t("ws.file.cancel"),
      })
      return true
    } catch {
      return false
    }
  }

  const openBelow = (path) => editor.openFilePaths.filter((open) => isAtOrBelow(open, path))

  const ACTIONS = {
    async newFile(node) {
      const name = await askName(t("ws.file.newFile"))
      if (!name) return
      const path = joinPath(node.path, name)
      await filesAPI.upload(path, "")
      await changed(node.path)
      await editor.openFile(path)
    },

    async newFolder(node) {
      const name = await askName(t("ws.file.newFolder"))
      if (!name) return
      await filesAPI.makeFolder(joinPath(node.path, name))
      await changed(node.path)
    },

    async upload(node) {
      await uploadFiles(node.path, await pickFiles())
    },

    async download(node) {
      const link = document.createElement("a")
      link.href = URL.createObjectURL(await filesAPI.readBlob(node.path))
      link.download = node.name
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    },

    async rename(node) {
      const open = openBelow(node.path)
      if (open.some((path) => editor.openFiles[path].dirty))
        return ElMessage.warning(t("ws.file.saveFirst"))
      const name = await askName(t("ws.file.rename"), node.name)
      if (!name || name === node.name) return
      const folder = folderOf(node.path)
      const target = joinPath(folder, name)
      await filesAPI.rename(node.path, target)
      const active = editor.activeFilePath
      for (const path of open) editor.closeFile(path)
      for (const path of open) await editor.openFile(target + path.slice(node.path.length))
      if (open.includes(active)) editor.selectFile(target + active.slice(node.path.length))
      else if (active) editor.selectFile(active)
      await changed(folder)
    },

    async delete(node) {
      const text = node.type === "directory" ? "ws.file.deleteFolder" : "ws.file.deleteFile"
      if (
        !(await confirmed(t(text, { name: node.name }), t("ws.file.delete"), t("ws.file.delete")))
      )
        return
      await filesAPI.remove(node.path)
      for (const path of openBelow(node.path)) editor.closeFile(path)
      await changed(folderOf(node.path))
    },
  }

  /** Save `files` in `folder` one after another, asking before one replaces another. */
  async function uploadFiles(folder, files) {
    if (!files.length) return
    try {
      for (const file of files) {
        uploading.value = file.name
        const path = joinPath(folder, file.name)
        try {
          await filesAPI.upload(path, file)
        } catch (err) {
          if (err?.response?.status !== 409) throw err
          const text = t("ws.file.replaceText", { name: baseName(path) })
          if (!(await confirmed(text, t("ws.file.replace"), t("ws.file.replace")))) continue
          await filesAPI.upload(path, file, { replace: true })
          await editor.syncFromDisk(path)
        }
      }
    } finally {
      uploading.value = ""
      await changed(folder)
    }
  }

  async function run(id, node) {
    try {
      await ACTIONS[id](node)
    } catch (err) {
      ElMessage.error(t("ws.file.failed", { error: apiErrorDetail(err) }))
    }
  }

  return { menuItems, run, uploading, handles: (id) => id in ACTIONS }
}
