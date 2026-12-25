<template>
  <el-dialog v-model="visible" :title="t('library.fromSource')" width="540px" align-center :close-on-click-modal="phase !== 'installing'" :show-close="phase !== 'installing'" @close="onClose">
    <div class="flex flex-col gap-3 kt-text-body">
      <p class="text-warm-500 kt-text-caption">{{ t("library.source.hint", { names: SPEC_FORMS }) }}</p>
      <dl v-if="onNode !== '_host'" class="flex gap-3 kt-text-caption">
        <dt class="text-warm-500">{{ t("library.machine") }}</dt>
        <dd class="font-medium text-warm-700 dark:text-warm-300 break-all" data-test="install-machine">{{ onNode }}</dd>
      </dl>

      <div>
        <label class="block kt-text-micro uppercase tracking-wider text-warm-500 mb-1">{{ t("library.source.label") }}</label>
        <el-input :aria-label="t('library.source.label')" v-model="source" data-control="source.address" size="small" placeholder="@kt-biome  •  https://github.com/owner/repo.git  •  /path/to/pack" :disabled="phase === 'installing'" @input="file = null" @keydown.enter="onInstall" />
        <div class="flex flex-wrap gap-2 mt-2">
          <button type="button" class="btn-secondary !py-1 !px-2 !kt-text-body" :disabled="phase === 'installing'" data-test="source-folder" @click="pickingFolder = true"><span class="i-carbon-folder kt-text-body mr-1" />{{ t("library.source.pickFolder") }}</button>
          <button type="button" class="btn-secondary !py-1 !px-2 !kt-text-body" :disabled="phase === 'installing'" data-test="source-zip" @click="fileInput.click()"><span class="i-carbon-document kt-text-body mr-1" />{{ t("library.source.pickZip") }}</button>
          <input ref="fileInput" type="file" accept=".zip,application/zip" class="hidden" data-test="source-zip-input" @change="onFile" />
        </div>
        <p class="kt-text-caption text-warm-500 mt-1 font-mono">{{ t("library.source.detected", { kind: detectedKind ? t(`library.source.kind.${detectedKind}`) : "—" }) }}</p>
      </div>

      <div v-if="!file">
        <label class="block kt-text-micro uppercase tracking-wider text-warm-500 mb-1">{{ t("library.source.name") }}</label>
        <el-input :aria-label="t('library.source.name')" v-model="nameOverride" size="small" :placeholder="t('library.source.nameHint')" />
      </div>

      <div v-if="detectedKind === 'path'" class="flex items-center gap-2">
        <el-checkbox v-model="editable" />
        <span class="kt-text-body text-warm-700 dark:text-warm-300">{{ t("library.source.editable", { flag: "-e" }) }}</span>
      </div>

      <section v-if="phase === 'installing'" class="flex items-center gap-2 py-1.5 text-warm-500 kt-text-caption">
        <span class="i-carbon-renew kt-text-body kohaku-pulse" />
        <span>{{ t("library.installing", { name: source }) }}</span>
      </section>

      <section v-if="phase === 'success'" class="flex items-center gap-2 py-1.5 text-sage-ink kt-text-body font-medium">
        <span class="i-carbon-checkmark-filled kt-text-body" />
        <span>{{ t("library.installedOk", { name: installedName }) }}</span>
      </section>
      <InstallNotes v-if="phase === 'success'" :notes="notes" />

      <section v-if="phase === 'error'" class="flex items-start gap-2 py-1.5 text-coral kt-text-caption">
        <span class="i-carbon-warning-alt-filled kt-text-body shrink-0 mt-0.5" />
        <span class="break-words" :class="refused ? 'whitespace-pre-line' : 'font-mono'">{{ refused || errorMessage }}</span>
      </section>
    </div>

    <template #footer>
      <el-button v-if="phase === 'success'" size="small" @click="onClose">{{ t("library.close") }}</el-button>
      <template v-else>
        <el-button size="small" :disabled="phase === 'installing'" @click="onClose">{{ t("library.cancel") }}</el-button>
        <el-button size="small" type="primary" :disabled="phase === 'installing' || !source.trim()" :loading="phase === 'installing'" data-control="source.install" @click="onInstall">
          <span v-if="phase !== 'installing'" class="i-carbon-download kt-text-body mr-1" />
          {{ phase === "error" ? t("library.again") : t("library.install") }}
        </el-button>
      </template>
    </template>
    <DirectoryPickerDialog v-model="pickingFolder" :on-node="onNode" @pick="onFolder" />
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import DirectoryPickerDialog from "@/design/dialog/DirectoryPickerDialog.vue"
import InstallNotes from "@/features/catalog/InstallNotes.vue"
import { saidOfService } from "@/features/chat/message/refused/refusedTool.js"
import { useI18n } from "@/platform/i18n/i18n"
import { marketplaceAPI } from "@/features/catalog/store/marketplaceApi"

const props = defineProps({
  open: { type: Boolean, default: false },
  /** The machine that gets the package; a path is one of its folders. */
  onNode: { type: String, default: "_host" },
})
const emit = defineEmits(["close", "installed"])

const SPEC_FORMS = "@name, @name@v1.2.0, @source/name"
const { t } = useI18n()
const source = ref("")
const nameOverride = ref("")
const editable = ref(false)
const phase = ref("idle") // idle | installing | success | error
const errorMessage = ref("")
const refused = computed(() => saidOfService(t, errorMessage.value))
const installedName = ref("")
const notes = ref([])
// A zip file of this device; the field shows its name then.
const file = ref(null)
const fileInput = ref(null)
const pickingFolder = ref(false)

const visible = computed({
  get: () => props.open,
  set: (v) => {
    if (!v) onClose()
  },
})

const detectedKind = computed(() => {
  const s = source.value.trim()
  if (!s) return ""
  if (s.startsWith("@")) return "marketplace"
  if (/\.zip([?#].*)?$/i.test(s)) return "zip"
  if (/^(https?|ssh|git|file):\/\/|^[\w.-]+@[\w.-]+:|\.git(@[^/\\]+)?$/i.test(s)) return "git"
  return "path"
})

watch(
  () => props.open,
  (v) => {
    if (v) {
      source.value = ""
      nameOverride.value = ""
      editable.value = false
      phase.value = "idle"
      errorMessage.value = ""
      installedName.value = ""
      notes.value = []
      file.value = null
    }
  },
)

function onFolder(path) {
  source.value = path
  file.value = null
}

function onFile(event) {
  const [picked] = event.target.files
  event.target.value = ""
  if (!picked) return
  file.value = picked
  source.value = picked.name
}

async function onInstall() {
  const spec = source.value.trim()
  if (!spec) return
  phase.value = "installing"
  errorMessage.value = ""
  try {
    // ``marketplaceAPI.install`` (POST /api/catalog/marketplace/install)
    // routes through ``install_package_spec`` on the backend, which
    // dispatches by spec shape: @-form → marketplace resolver →
    // ref-pinned clone; URL → git clone; local path → copy or .link.
    // Editable is honored only on local paths (backend rejects
    // editable on marketplace specs with a clear error message).
    const data = file.value
      ? await marketplaceAPI.installFile(file.value, { onNode: props.onNode })
      : await marketplaceAPI.install({
          spec,
          name: nameOverride.value.trim() || null,
          onNode: props.onNode,
          editable: editable.value && detectedKind.value === "path",
        })
    installedName.value = data.name || spec
    notes.value = data.notes || []
    phase.value = "success"
    emit("installed", { name: data.name || spec, notes: notes.value })
  } catch (err) {
    phase.value = "error"
    errorMessage.value = err?.response?.data?.detail || err?.message || String(err)
  }
}

function onClose() {
  if (phase.value === "installing") return
  emit("close")
}
</script>
