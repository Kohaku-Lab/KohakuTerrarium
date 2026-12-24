<template>
  <div class="h-full w-full">
    <EditorFrame frame-id="creature-editor" :active-tab="activeTab">
      <template #head>
        <CreatureHead :name="creature.name || displayName" :dirty="creature.dirty" :saving="creature.saving" @back="goBack" @save="onSave" @discard="onDiscard" @run="onRun" />
      </template>

      <template #left>
        <CreaturePool />
      </template>

      <template #main>
        <div v-if="creature.loading && !creature.saved" class="h-full flex items-center justify-center text-warm-500 kt-text-body">
          {{ t("studio.common.loading") }}
        </div>
        <div v-else-if="creature.error" class="h-full flex flex-col items-center justify-center gap-2 text-warm-500 px-6">
          <div class="i-carbon-warning text-2xl text-coral" />
          <div class="max-w-full kt-text-body text-coral whitespace-pre-line [overflow-wrap:anywhere]">
            {{ creature.error.message || t("studio.common.error") }}
          </div>
          <KButton variant="ghost" size="sm" @click="reload">
            {{ t("common.retry") }}
          </KButton>
        </div>
        <div v-else class="h-full flex flex-col">
          <RefusalLine v-if="creature.refusal" :refusal="creature.refusal" unsaved />
          <CreatureMain class="flex-1 min-h-0" :config="creature.config" :prompts="creature.prompts" :effective="creature.effective" :validation-errors="creature.validationErrors" :validation-warnings="creature.validationWarnings" @patch="onPatch" @remove="onRemove" @patch-entry="onPatchEntry" @prompt="(file, text) => creature.setPromptFile(file, text)" @override="(kind, name) => creature.addModule(kind, name)">
            <template #note>
              <PackageNote v-if="creature.saved" :pkg="ws.summary?.package">
                <KButton size="sm" variant="secondary" icon="i-carbon-copy" :disabled="copying || creature.saving" data-test="creature-copy" @click="onCopy">{{ t(copyTexts(ws.summary?.package).button) }}</KButton>
              </PackageNote>
            </template>
          </CreatureMain>
        </div>
      </template>

      <template #right>
        <CreatureDetail :target="ui.hoverTarget" :name="creature.name" :config="creature.config" :effective="creature.effective" />
      </template>

      <template #status>
        <span v-if="creature.saving" class="text-iolite dark:text-iolite-light">
          {{ t("studio.frame.saving") }}
        </span>
        <span v-else-if="creature.loading">{{ t("studio.common.loading") }}</span>
        <span v-else-if="creature.dirty" class="text-iolite dark:text-iolite-light"> ● {{ t("studio.frame.unsaved") }} </span>
        <span v-else-if="creature.saved">✓ {{ t("studio.frame.saved") }}</span>
        <div class="flex-1" />
        <ModelPickerFooter v-if="creature.saved" :config="creature.config" @patch="onPatch" />
        <span class="ml-2">Ctrl/Cmd-S</span>
      </template>
    </EditorFrame>
    <NewSessionDialog v-if="runConfig" :initial-config="runConfig" @started="(run) => run.opened && setAppMode('terrarium')" @close="runConfig = ''" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import NewSessionDialog from "@/features/shell/newSession/NewSessionDialog.vue"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { creatureAPI } from "@/features/studio/api/api"
import { PROJECT_REF, rememberWorkspace } from "@/features/studio/app/useStudioRoute"
import KButton from "@/features/studio/common/KButton.vue"
import RefusalLine from "@/features/studio/common/RefusalLine.vue"
import PackageNote from "@/features/catalog/PackageNote.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import CreatureDetail from "@/features/studio/creature/CreatureDetail.vue"
import CreatureHead from "@/features/studio/creature/CreatureHead.vue"
import CreatureMain from "@/features/studio/creature/CreatureMain.vue"
import CreaturePool from "@/features/studio/creature/CreaturePool.vue"
import ModelPickerFooter from "@/features/studio/creature/ModelPickerFooter.vue"
import EditorFrame from "@/features/studio/frame/EditorFrame.vue"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioUiStore } from "@/features/studio/store/ui"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useStudioNav } from "@/features/studio/store/useStudioNav"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

const props = defineProps({
  creatureNameProp: { type: String, required: true },
})

const { t } = useI18n()
const studioNav = useStudioNav()

const ws = useStudioWorkspaceStore()
const creature = useStudioCreatureStore()
const catalog = useStudioCatalogStore()
const ui = useStudioUiStore()

registerUnsaved("studio", () => creature.dirty)

const displayName = computed(() => props.creatureNameProp)

const activeTab = ref("creature")

onMounted(async () => {
  await ws.hydrate()
  if (!ws.isOpen) {
    return
  }
  await Promise.all([catalog.fetchAll(), reload()])
  window.addEventListener("keydown", onKeyDown, { capture: true })
  window.addEventListener("beforeunload", onBeforeUnload)
})

onUnmounted(() => {
  window.removeEventListener("keydown", onKeyDown, { capture: true })
  window.removeEventListener("beforeunload", onBeforeUnload)
  creature.close()
})

watch(displayName, async (n, prev) => {
  if (n !== prev) await reload()
})

async function reload() {
  ui.clearHoverTarget({ immediate: true })
  if (displayName.value) {
    await creature.load(displayName.value)
  }
}

function goBack() {
  if (ws.root) {
    studioNav.openWorkspace(ws.root)
  } else {
    studioNav.openHome()
  }
}

function onPatch(path, value) {
  creature.patch(path, value)
}

function onRemove(kind, name) {
  creature.removeModule(kind, name)
}

function onPatchEntry(kind, name, key, value) {
  creature.patchEntry(kind, name, key, value)
}

async function onSave() {
  if (!creature.dirty || creature.saving) return
  const res = await creature.save()
  if (res?.ok) {
    ws.refresh().catch(() => {})
  }
}

function onDiscard() {
  creature.discard()
}

const copying = ref(false)

/** Open a copy in the user's own project; what is not saved yet goes with it. */
async function onCopy() {
  copying.value = true
  try {
    const before = creature.saved
    const unsaved = creature.dirty ? JSON.parse(JSON.stringify(creature.draft)) : null
    const made = await creatureAPI.copy(creature.name)
    if (unsaved) {
      const config = { ...unsaved.config }
      // The copy may have another name, and names its base from where it is now.
      for (const key of ["name", "base_config"]) if (config[key] === before.config[key]) config[key] = made.config[key]
      creature.leaveDraft(made.path, { ...unsaved, name: made.name, path: made.path, config })
      creature.discard()
    }
    const { done } = copyTexts(ws.summary?.package)
    await ws.open(PROJECT_REF)
    rememberWorkspace(PROJECT_REF)
    ElMessage.success(t(done, { name: made.name }))
    studioNav.openCreature(made.name, { workspace: made.root })
    // Under another name the page loads it by itself.
    await Promise.all([catalog.fetchAll(), made.name === displayName.value ? reload() : null])
  } catch (err) {
    ElMessage.error(err?.message || String(err))
  } finally {
    copying.value = false
  }
}

const runConfig = ref("")

/** Run starts a session from what is on disk, so unsaved edits are saved first. */
async function onRun() {
  if (creature.dirty) {
    const res = await creature.save()
    if (!res?.ok) return
    ws.refresh().catch(() => {})
  }
  const listed = ws.creatures.find((c) => c.name === creature.name)
  runConfig.value = listed?.ref || creature.saved?.path || ""
}

function onKeyDown(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault()
    onSave()
  }
  if (e.key === "Escape" && document.activeElement instanceof HTMLElement) {
    document.activeElement.blur()
  }
}

function onBeforeUnload(e) {
  if (creature.dirty) {
    e.preventDefault()
    e.returnValue = ""
  }
}
</script>
