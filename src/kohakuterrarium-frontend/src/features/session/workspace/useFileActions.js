import { signsShown } from "@/design/format/signs"
import { ElMessage, ElMessageBox } from "element-plus"
import { computed, ref } from "vue"

import { baseName } from "@/features/files/languageOf"
import {
  folderOf,
  isAtOrBelow,
  isFileName,
  joinPath,
} from "@/features/session/model/workspace/filePaths"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { useEditorStore } from "@/features/editor/editor"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { filesAt } from "@/features/files/filesAt"

/**
 * What a person can do with the files of a tree: create, upload, download,
 * rename and delete, on the machine `node()`. `changed(folder)` follows every
 * change with the folder whose content is new; `pickFiles()` lets the person
 * choose files; `opens` shows a new file in the editor.
 */
export function useFileActions({ changed, pickFiles, node: machine, opens = true }) {
  const t = useV2T()
  const editor = useEditorStore()
  // `{ key, name }` of the transfer that runs.
  const transfer = ref(null)
  const progress = computed(() =>
    transfer.value ? t(transfer.value.key, { name: signsShown(transfer.value.name) }) : "",
  )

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

  const openBelow = (path, place) =>
    editor.openFilePaths.filter(
      (open) => isAtOrBelow(open, path) && editor.openFiles[open].node === place,
    )

  const ACTIONS = {
    async newFile(node, place) {
      const name = await askName(t("ws.file.newFile"))
      if (!name) return
      const path = joinPath(node.path, name)
      await filesAt(place).upload(path, "")
      await changed(node.path)
      if (opens) await editor.openFile(path, place)
    },

    async newFolder(node, place) {
      const name = await askName(t("ws.file.newFolder"))
      if (!name) return
      await filesAt(place).makeFolder(joinPath(node.path, name))
      await changed(node.path)
    },

    async upload(node, place) {
      await uploadFiles(node.path, await pickFiles(), place)
    },

    async download(node, place) {
      const link = document.createElement("a")
      transfer.value = { key: "ws.file.downloading", name: node.name }
      try {
        link.href = URL.createObjectURL(await filesAt(place).readBlob(node.path))
      } finally {
        transfer.value = null
      }
      link.download = node.name
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    },

    async rename(node, place) {
      const open = openBelow(node.path, place)
      if (open.some((path) => editor.openFiles[path].dirty))
        return ElMessage.warning(t("ws.file.saveFirst"))
      const name = await askName(t("ws.file.rename"), node.name)
      if (!name || name === node.name) return
      const folder = folderOf(node.path)
      const target = joinPath(folder, name)
      await filesAt(place).rename(node.path, target)
      const active = editor.activeFilePath
      for (const path of open) editor.closeFile(path)
      for (const path of open) await editor.openFile(target + path.slice(node.path.length), place)
      if (open.includes(active)) editor.selectFile(target + active.slice(node.path.length))
      else if (active) editor.selectFile(active)
      await changed(folder)
    },

    async delete(node, place) {
      const text = node.type === "directory" ? "ws.file.deleteFolder" : "ws.file.deleteFile"
      if (
        !(await confirmed(
          t(text, { name: signsShown(node.name) }),
          t("ws.file.delete"),
          t("ws.file.delete"),
        ))
      )
        return
      await filesAt(place).remove(node.path)
      for (const path of openBelow(node.path, place)) editor.closeFile(path)
      await changed(folderOf(node.path))
    },
  }

  /** Save the `chosen` files in `folder` one after another, asking before one replaces another. */
  async function uploadFiles(folder, chosen, place) {
    if (!chosen.length) return
    const { upload } = filesAt(place)
    void warnOfFullDisk(folder, chosen, place)
    try {
      for (const file of chosen) {
        transfer.value = { key: "ws.file.uploading", name: file.name }
        const path = joinPath(folder, file.name)
        try {
          await upload(path, file)
        } catch (err) {
          if (err?.response?.data?.code !== "exists") throw err
          const text = t("ws.file.replaceText", { name: baseName(path) })
          if (!(await confirmed(text, t("ws.file.replace"), t("ws.file.replace")))) continue
          await upload(path, file, { replace: true })
          for (const open of openBelow(path, place)) await editor.syncFromDisk(open)
        }
      }
    } finally {
      transfer.value = null
      await changed(folder)
    }
  }

  /** Say when the files need more room than the disk has; the upload goes on. */
  async function warnOfFullDisk(folder, chosen, place) {
    const needed = chosen.reduce((sum, file) => sum + (file.size || 0), 0)
    const free = await filesAt(place)
      .freeSpace(folder)
      .catch(() => Infinity)
    if (needed <= free) return
    const text = { needed: formatBytes(needed), free: formatBytes(free) }
    ElMessage.warning({ message: t("ws.file.lowSpace", text), duration: 10000, showClose: true })
  }

  async function run(id, node) {
    try {
      await ACTIONS[id](node, machine())
    } catch (err) {
      ElMessage.error(t("ws.file.failed", { error: apiErrorDetail(err) }))
    }
  }

  return { menuItems, run, progress, handles: (id) => id in ACTIONS }
}
