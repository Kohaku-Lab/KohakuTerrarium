<template>
  <el-drawer v-model="visible" :title="t('registry.editFilesTitle', { name: PROJECTS[shown] ? t(PROJECTS[shown]) : shown })" size="60%" direction="rtl">
    <div class="h-full flex flex-col gap-3 kt-text-body">
      <div v-if="loading" class="py-8 text-center text-secondary">{{ t("common.loading") }}</div>
      <template v-else>
        <div class="flex flex-col sm:flex-row gap-3 flex-1 min-h-0">
          <!-- File list: stacks above the editor on mobile (capped
               height so the editor still gets the bulk of the
               viewport), a column beside it on >=sm. -->
          <div class="w-full sm:w-[min(22rem,45%)] shrink-0 max-h-40 sm:max-h-none border-b sm:border-b-0 sm:border-r border-warm-200 dark:border-warm-700 sm:pr-2 overflow-y-auto">
            <div class="kt-text-caption text-warm-400 mb-2">{{ t("registry.editFilesCount", { n: editableFiles.length }) }}</div>
            <ul class="list-none space-y-0.5">
              <li v-for="f in editableFiles" :key="f.path">
                <button class="w-full text-left kt-text-body px-2 py-1 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="{ 'bg-warm-100 dark:bg-warm-800 font-medium': currentFile === f.path }" @click="openFile(f.path)" :title="f.path">
                  <PathText class="font-mono" :path="f.path" />
                </button>
              </li>
            </ul>
          </div>

          <!-- Editor area -->
          <div class="flex-1 min-w-0 flex flex-col gap-2">
            <div v-if="!currentFile" class="flex-1 grid place-items-center text-warm-400">
              {{ t("registry.editPickFile") }}
            </div>
            <template v-else>
              <div class="flex items-center justify-between gap-2">
                <span class="font-mono kt-text-caption text-warm-500 truncate">{{ currentFile }}</span>
                <div class="flex gap-2 items-center">
                  <span v-if="dirty" class="kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("registry.editUnsaved") }}</span>
                  <el-button size="small" :loading="saving" :disabled="!dirty" type="primary" @click="save">{{ t("common.save") }}</el-button>
                </div>
              </div>
              <PackageNote :pkg="about" :copy-loads="part?.copy_loads">
                <el-button v-if="part" size="small" :loading="copying" data-test="part-copy" @click="copy">{{ t(copyTexts(about).button) }}</el-button>
              </PackageNote>
              <el-input :aria-label="t('common.edit')" v-model="content" type="textarea" :rows="22" class="font-mono" @input="onEdit" />
              <p v-if="saveError" class="kt-text-caption text-coral">{{ saveError }}</p>
            </template>
          </div>
        </div>
      </template>
    </div>
  </el-drawer>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import PathText from "@/design/PathText.vue"
import PackageNote from "@/features/catalog/PackageNote.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import { registryAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  packageName: { type: String, default: "" },
})
const emit = defineEmits(["update:modelValue"])
const { t } = useI18n()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit("update:modelValue", v),
})

// The package whose files are shown: the one asked for, or the project after a copy.
const PROJECTS = { "@": "studioApp.ws.project", "@mine": "studioApp.ws.mine" }
const shown = ref("")
const about = ref(null)
const parts = ref([])
const copying = ref(false)

/** What the files of a creature or module begin with: its folder, or its name with the dot. */
const start = ({ kind, path }) => (kind === "creatures" ? `${path}/` : path.replace(/[^.]*$/, ""))
/** The creature or module the open file is of. */
const part = computed(() => parts.value.find((p) => currentFile.value.startsWith(start(p))))

const loading = ref(false)
const files = ref([])
const currentFile = ref("")
const content = ref("")
const originalSha = ref("")
const dirty = ref(false)
const saving = ref(false)
const saveError = ref("")

const _TEXT_SUFFIXES = [".yaml", ".yml", ".json", ".md", ".markdown", ".txt", ".py", ".toml", ".ini", ".cfg", ".jinja", ".jinja2", ".j2", ".sh"]
const editableFiles = computed(() => files.value.filter((f) => !f.is_dir && _TEXT_SUFFIXES.some((s) => f.path.toLowerCase().endsWith(s))))

async function load() {
  const of = shown.value
  if (!of) return
  loading.value = true
  currentFile.value = ""
  content.value = ""
  originalSha.value = ""
  dirty.value = false
  saveError.value = ""
  try {
    const [listed, known] = await Promise.all([registryAPI.listFiles(of), registryAPI.parts(of)])
    if (shown.value !== of) return
    files.value = listed
    about.value = known.package
    parts.value = known.parts
  } catch (e) {
    if (shown.value !== of) return
    ElMessage.error(e?.response?.data?.detail || e.message || "load failed")
    files.value = []
    about.value = null
    parts.value = []
  } finally {
    if (shown.value === of) loading.value = false
  }
}

/** Tells later whether the file open now is still the open one. */
function stillOpen() {
  const [of, path] = [shown.value, currentFile.value]
  return () => shown.value === of && currentFile.value === path
}

async function openFile(path) {
  if (dirty.value) {
    const ok = await confirmDiscard()
    if (!ok) return
  }
  currentFile.value = path
  saveError.value = ""
  const isOpen = stillOpen()
  try {
    const data = await registryAPI.readFile(shown.value, path)
    if (!isOpen()) return
    content.value = data.content
    originalSha.value = data.sha256
    dirty.value = false
  } catch (e) {
    if (!isOpen()) return
    saveError.value = e?.response?.data?.detail || e.message || "read failed"
    content.value = ""
  }
}

function onEdit() {
  dirty.value = true
}

async function save() {
  saving.value = true
  saveError.value = ""
  const [path, text, isOpen] = [currentFile.value, content.value, stillOpen()]
  try {
    const r = await registryAPI.writeFile(shown.value, path, text, originalSha.value || null)
    ElMessage.success(t("registry.fileSaved", { path }))
    if (!isOpen()) return
    originalSha.value = r.sha256
    dirty.value = content.value !== text
  } catch (e) {
    const problem = e?.response?.data?.detail || e.message || "save failed"
    if (isOpen()) saveError.value = problem
    else ElMessage.error(`${path}: ${problem}`)
  } finally {
    saving.value = false
  }
}

/** Go on in a copy in the user's own project, with what is not saved yet. */
async function copy() {
  copying.value = true
  try {
    const of = part.value
    const { done } = copyTexts(about.value)
    const made = await registryAPI.copyPart(shown.value, of.kind, of.name)
    const unsaved = dirty.value ? content.value : null
    const file = start(made) + currentFile.value.slice(start(of).length)
    dirty.value = false
    shown.value = made.package
    await load()
    await openFile(file)
    if (unsaved !== null) {
      content.value = unsaved
      dirty.value = true
    }
    ElMessage.success(t(done, { name: made.name }))
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message)
  } finally {
    copying.value = false
  }
}

async function confirmDiscard() {
  // Lightweight: window.confirm avoids pulling in another ElMessageBox.
  return window.confirm(t("registry.editDiscardConfirm"))
}

watch(
  () => [visible.value, props.packageName],
  ([v]) => {
    if (!v) return
    shown.value = props.packageName
    load()
  },
)
</script>
