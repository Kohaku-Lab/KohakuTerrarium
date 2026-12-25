<template>
  <el-dialog v-model="visible" :title="t('library.confirm.title')" width="520px" align-center :close-on-click-modal="phase !== 'installing'" :show-close="phase !== 'installing'" @close="onClose">
    <div v-if="pkg" class="flex flex-col gap-4 kt-text-body">
      <!-- Summary -->
      <section class="flex flex-col gap-2">
        <p class="text-warm-700 dark:text-warm-300">{{ t("library.confirm.risk") }}</p>

        <dl class="grid grid-cols-[100px_1fr] gap-x-3 gap-y-1 kt-text-caption">
          <template v-if="remote">
            <dt class="text-warm-500">{{ t("library.machine") }}</dt>
            <dd class="font-medium text-warm-700 dark:text-warm-300 break-all" data-test="install-machine">{{ onNode }}</dd>
          </template>

          <dt class="text-warm-500">{{ t("library.confirm.package") }}</dt>
          <dd class="font-medium text-warm-700 dark:text-warm-300 break-all">{{ pkg.name }}</dd>

          <dt class="text-warm-500">{{ t("library.confirm.version") }}</dt>
          <dd class="font-mono text-warm-700 dark:text-warm-300">{{ versionLabel }}</dd>

          <dt class="text-warm-500">{{ t("library.confirm.author") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ pkg.author || "—" }}</dd>

          <dt class="text-warm-500">{{ t("library.confirm.license") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ pkg.license || "—" }}</dd>

          <dt class="text-warm-500">{{ t("library.confirm.framework") }}</dt>
          <dd class="font-mono kt-text-body text-warm-700 dark:text-warm-300">{{ pkg.framework || t("library.confirm.any") }}</dd>

          <dt class="text-warm-500">{{ t("library.confirm.source") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300 break-all">
            <a v-if="pkg.repo" :href="pkg.repo" target="_blank" rel="noopener noreferrer" class="text-iolite dark:text-iolite-light hover:underline inline-flex items-center gap-1">
              {{ pkg.repo }}
              <span class="i-carbon-launch kt-text-body" />
            </a>
            <span v-else>—</span>
          </dd>
        </dl>
      </section>

      <!-- Version selector (when multiple non-yanked versions exist) -->
      <section v-if="selectableVersions.length > 1">
        <label class="kt-text-micro uppercase tracking-wider text-warm-500 block mb-1">{{ t("library.confirm.version") }}</label>
        <select :aria-label="t('library.confirm.version')" v-model="selectedTag" class="input-field !kt-text-body cursor-pointer">
          <option v-for="v in selectableVersions" :key="v.tag" :value="v.tag">
            {{ v.tag }}<template v-if="v.released"> — {{ v.released }}</template>
          </option>
        </select>
      </section>

      <p v-if="untried && phase !== 'success'" class="flex items-start gap-2 kt-text-caption text-amber-shadow dark:text-amber-light">
        <span class="i-carbon-warning-alt kt-text-body shrink-0 mt-0.5" />
        <span>{{ t("library.confirm.untried", { range: untried }) }}</span>
      </p>

      <!-- Status -->
      <section v-if="phase === 'installing'" class="flex items-center gap-2 py-2 text-warm-500 kt-text-caption">
        <span class="i-carbon-renew kt-text-body kohaku-pulse" />
        <span>{{ t("library.installing", { name: `${pkg.name}@${selectedTag}` }) }}</span>
      </section>

      <section v-if="phase === 'success'" class="flex items-center gap-2 py-2 text-sage-ink kt-text-body font-medium">
        <span class="i-carbon-checkmark-filled kt-text-body" />
        <span>{{ t("library.installedOk", { name: installedName || pkg.name }) }}</span>
      </section>
      <InstallNotes v-if="phase === 'success'" :notes="notes" />

      <section v-if="phase === 'error'" class="flex items-start gap-2 py-2 text-coral kt-text-caption">
        <span class="i-carbon-warning-alt-filled kt-text-body shrink-0 mt-0.5" />
        <span class="break-words" :class="refused ? 'whitespace-pre-line' : 'font-mono'">{{ refused || errorMessage }}</span>
      </section>
    </div>

    <template #footer>
      <el-button v-if="phase === 'success'" size="small" data-control="package.done" @click="onClose">{{ t("library.close") }}</el-button>
      <template v-else>
        <el-button size="small" :disabled="phase === 'installing'" @click="onClose">{{ t("library.cancel") }}</el-button>
        <el-button size="small" type="primary" :disabled="phase === 'installing' || !pkg" :loading="phase === 'installing'" data-control="package.confirm" @click="onInstall">
          <span v-if="phase !== 'installing'" class="i-carbon-download kt-text-body mr-1" />
          {{ phase === "error" ? t("library.again") : t("library.install") }}
        </el-button>
      </template>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import InstallNotes from "@/features/catalog/InstallNotes.vue"
import { useMarketplaceStore } from "@/features/catalog/store/marketplace"
import { saidOfService } from "@/features/chat/message/refused/refusedTool.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  open: { type: Boolean, default: false },
  pkg: { type: Object, default: null },
  /** The machine that gets the package. */
  onNode: { type: String, default: "_host" },
})
const remote = computed(() => props.onNode !== "_host")
const emit = defineEmits(["close", "installed"])

const { t } = useI18n()
const marketplace = useMarketplaceStore()

const phase = ref("idle") // idle | installing | success | error
const errorMessage = ref("")
const refused = computed(() => saidOfService(t, errorMessage.value))
const installedName = ref("")
const notes = ref([])
const selectedTag = ref("")

const visible = computed({
  get: () => props.open,
  set: (v) => {
    if (!v) onClose()
  },
})

const selectableVersions = computed(() => {
  const versions = props.pkg?.versions || []
  // Hide yanked from the selector; users can still type the
  // explicit @name@version via the CLI for reproducibility.
  return versions.filter((v) => !v.yanked)
})

// What the server installs for a bare ``@name``: the newest version whose
// author names this KT, else the newest one.
const suggested = computed(() => selectableVersions.value.find((v) => v.fits !== false) || selectableVersions.value[0])

const versionLabel = computed(() => selectedTag.value || (suggested.value?.tag ?? "?"))

const untried = computed(() => {
  const version = selectableVersions.value.find((v) => v.tag === selectedTag.value)
  return version?.fits === false ? version.framework || props.pkg.framework : ""
})

watch(
  () => props.pkg,
  (pkg) => {
    phase.value = "idle"
    errorMessage.value = ""
    installedName.value = ""
    notes.value = []
    selectedTag.value = suggested.value?.tag || pkg?.versions?.[0]?.tag || ""
  },
  { immediate: true },
)

async function onInstall() {
  if (!props.pkg) return
  phase.value = "installing"
  errorMessage.value = ""
  // Name the version only when it is not the suggested one: a named version stays pinned.
  const spec = selectedTag.value && selectedTag.value !== suggested.value?.tag ? `@${props.pkg.name}@${selectedTag.value}` : `@${props.pkg.name}`
  try {
    const done = await marketplace.install(spec, { onNode: props.onNode })
    installedName.value = done.name
    notes.value = done.notes || []
    phase.value = "success"
    emit("installed", { name: done.name })
  } catch (err) {
    phase.value = "error"
    errorMessage.value = err?.response?.data?.detail || err?.message || String(err)
  }
}

function onClose() {
  if (phase.value === "installing") return // block close during install
  emit("close")
}
</script>
