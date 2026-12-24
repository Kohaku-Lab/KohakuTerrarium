<template>
  <div class="settings-pane flex flex-col gap-3 max-w-4xl kt-text-body">
    <p class="kt-text-caption text-warm-400 mb-2">{{ t("advanced.description") }}</p>

    <div class="advanced-files kt-v2-card overflow-x-auto">
      <table class="w-full kt-text-caption">
        <thead>
          <tr class="text-left text-warm-400 kt-text-caption">
            <th class="px-3 py-2">{{ t("advanced.colName") }}</th>
            <th v-if="!isCompact" class="advanced-more px-3 py-2">{{ t("advanced.colKind") }}</th>
            <th v-if="!isCompact" class="px-3 py-2 text-right">{{ t("advanced.colSize") }}</th>
            <th v-if="!isCompact" class="advanced-time px-3 py-2">{{ t("advanced.colMtime") }}</th>
            <th class="px-3 py-2 text-right">{{ t("advanced.colActions") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="f in files" :key="f.name" class="border-t border-warm-100 dark:border-warm-800 align-middle">
            <td class="px-3 py-2 font-mono" :class="isCompact ? '' : 'w-full max-w-0 min-w-40'">
              {{ f.name }}
              <span v-if="isCompact" class="block kt-text-caption text-warm-400 break-all">{{ f.path }}</span>
              <span v-else class="block text-warm-400 text-left truncate [direction:rtl]" :title="f.path"
                ><bdi>{{ f.path }}</bdi></span
              >
              <span v-if="isCompact && !f.exists" class="block kt-text-caption text-warm-400 font-sans">{{ t("advanced.notExist") }}</span>
            </td>
            <td v-if="!isCompact" class="advanced-more px-3 py-2">{{ f.kind }}</td>
            <td v-if="!isCompact" class="px-3 py-2 text-right text-warm-400 whitespace-nowrap">{{ f.exists ? formatSize(f.size) : "—" }}</td>
            <td v-if="!isCompact" class="advanced-time px-3 py-2 text-warm-400 whitespace-nowrap">{{ f.exists ? formatTime(f.mtime) : t("advanced.notExist") }}</td>
            <td class="px-3 py-2 text-right whitespace-nowrap">
              <el-button size="small" plain :aria-label="t('common.edit')" @click="openFile(f)">
                <span class="i-carbon-edit" :class="isCompact ? '' : 'mr-1'" />
                <span v-if="!isCompact" class="advanced-more">{{ t("common.edit") }}</span>
              </el-button>
              <el-button size="small" plain :aria-label="t('advanced.download')" :disabled="!f.exists" @click="downloadFile(f)">
                <span class="i-carbon-download" :class="isCompact ? '' : 'mr-1'" />
                <span v-if="!isCompact" class="advanced-more">{{ t("advanced.download") }}</span>
              </el-button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Editor modal -->
    <el-dialog v-model="editorOpen" :title="t('advanced.editTitle', { name: editing?.name || '' })" width="800px" :close-on-click-modal="false" :before-close="onDialogClose">
      <div v-if="editorLoading" class="py-8 text-center text-secondary">{{ t("common.loading") }}</div>
      <template v-else>
        <p class="kt-text-caption text-warm-400 mb-2 font-mono truncate">{{ editing?.path }}</p>
        <el-input v-model="editorContent" type="textarea" :rows="22" class="font-mono" @input="dirty = true" />
        <p v-if="saveError" class="kt-text-caption text-coral mt-2">{{ saveError }}</p>
        <p v-if="!editing?.exists" class="kt-text-caption text-amber-shadow dark:text-amber-light mt-2">
          {{ t("advanced.newFileHint") }}
        </p>
        <p v-if="dirty" class="kt-text-caption text-amber-shadow dark:text-amber-light mt-2">
          {{ t("advanced.unsaved") }}
        </p>
      </template>
      <template #footer>
        <el-button @click="onDialogClose(() => (editorOpen = false))">{{ t("common.close") }}</el-button>
        <el-button type="primary" :loading="saving" :disabled="!dirty" @click="save">{{ t("common.save") }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref } from "vue"
import { ElMessage } from "element-plus"

import { settingsAPI } from "@/platform/api/api"
import { dateText } from "@/platform/time/dateText"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const { isCompact } = useDensity()

const files = ref([])
const editing = ref(null)
const editorOpen = ref(false)
const editorLoading = ref(false)
const editorContent = ref("")
const editorSha = ref("")
const dirty = ref(false)
const saving = ref(false)
const saveError = ref("")

async function load() {
  try {
    files.value = await settingsAPI.listConfigFiles()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message || "load failed")
  }
}

async function openFile(f) {
  editing.value = f
  editorOpen.value = true
  editorLoading.value = true
  editorContent.value = ""
  editorSha.value = ""
  dirty.value = false
  saveError.value = ""
  try {
    const data = await settingsAPI.readConfigFile(f.name)
    editorContent.value = data.content || ""
    editorSha.value = data.sha256
  } catch (e) {
    saveError.value = e?.response?.data?.detail || e.message || "read failed"
  } finally {
    editorLoading.value = false
  }
}

async function save() {
  if (!editing.value) return
  saving.value = true
  saveError.value = ""
  try {
    const r = await settingsAPI.writeConfigFile(editing.value.name, editorContent.value, editorSha.value || null)
    editorSha.value = r.sha256
    dirty.value = false
    ElMessage.success(t("advanced.saved", { name: editing.value.name }))
    await load()
  } catch (e) {
    saveError.value = e?.response?.data?.detail || e.message || "save failed"
  } finally {
    saving.value = false
  }
}

function onDialogClose(done) {
  if (dirty.value && !window.confirm(t("advanced.discardConfirm"))) {
    return
  }
  if (typeof done === "function") done()
  else editorOpen.value = false
}

function formatSize(bytes) {
  if (!bytes) return "0 B"
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatTime(ts) {
  if (!ts) return "—"
  return dateText(new Date(ts * 1000))
}

function downloadFile(f) {
  // Trigger a browser download via a blob URL — content fetched
  // through the same read endpoint to honour the server-side
  // whitelist + size guard.
  settingsAPI.readConfigFile(f.name).then((data) => {
    const blob = new Blob([data.content], { type: "text/plain;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = f.path.split(/[/\\]/).pop() || `${f.name}.txt`
    a.click()
    URL.revokeObjectURL(url)
  })
}

load()
</script>

<style scoped>
.advanced-files {
  container-type: inline-size;
}
/* Without room the buttons are signs alone and the kind is left to the file name. */
@container (max-width: 40rem) {
  .advanced-more {
    display: none;
  }
}
@container (max-width: 34rem) {
  .advanced-time {
    display: none;
  }
}
</style>
