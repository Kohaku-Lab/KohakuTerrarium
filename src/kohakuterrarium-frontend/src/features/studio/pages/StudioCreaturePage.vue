<template>
  <div class="h-full w-full">
    <StudioFrame v-model:side="side" :name="raised.title.value" :within="part?.name || ''" :rename="rename" :forward="raised.forward.value" :marks="marks" :changed="changed" @back="goBack" @up="design.close()">
      <template #face
        ><LookFace :id="looks.creature" :size="28" chosen><span :class="CREATURE_ICON" /></LookFace
      ></template>
      <template #actions="{ narrow }">
        <PastButton v-if="!part && creature.saved" :small="narrow" />
        <button v-if="!(narrow && part)" type="button" class="h-9 px-4 tight:px-3 rounded-lg flex items-center gap-1.5 kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!creature.saved" :title="t('studioApp.run.hint')" :aria-label="t('studioApp.run.label')" data-test="creature-run" @click="onRun"><span class="i-carbon-chat-launch" aria-hidden="true" />{{ t(narrow ? "studioApp.run.short" : "studioApp.run.label") }}</button>
      </template>
      <template v-if="raised.state.value?.compared && !raised.state.value.compared.without" #whole><CompareView :name="creatureNameProp" :raised="raised" /></template>
      <template #design>
        <DesignNotes :copying="copying" @copy="onCopy" />
        <template v-if="creature.saved">
          <PartPage v-if="part" :key="`${creatureNameProp}/${part.kind}:${part.name}`" :row="part" />
          <CreatureDesign v-else />
        </template>
      </template>
      <template #build-face
        ><LookFace :id="looks.keeper" :size="32" chosen><span class="i-carbon-tools" /></LookFace
      ></template>
      <template #try-face
        ><LookFace :id="looks.creature" :size="32" chosen><span :class="CREATURE_ICON" /></LookFace
      ></template>
      <template #build="{ narrow }"><TalkBody kind="keeper" :raised="raised" :seen="part?.name || raised.title.value" :alone="narrow" /></template>
      <template #try="{ narrow }"><TalkBody kind="trial" :raised="raised" :alone="narrow" /></template>
    </StudioFrame>
    <NewSessionDialog v-if="run.config" :mode="run.mode" :initial-config="run.config" @started="(started) => started.opened && setAppMode('terrarium')" @close="run = {}" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { copyTexts } from "@/features/catalog/packageCopy"
import { wantedQuestions } from "@/state/waiting/wanted"
import LookFace from "@/features/looks/figure/LookFace.vue"
import NewSessionDialog from "@/features/newSession/NewSessionDialog.vue"
import { setAppMode } from "@/state/tabs/useAppMode"
import { creatureAPI, raiseAPI } from "@/features/studio/store/api"
import { CREATURE_ICON, folderOf } from "@/features/studio/app/studioKinds"
import { PROJECT_REF, rememberWorkspace } from "@/features/studio/app/useStudioRoute"
import CreatureDesign from "@/features/studio/design/creature/CreatureDesign.vue"
import DesignNotes from "@/features/studio/design/DesignNotes.vue"
import StudioFrame from "@/features/studio/design/frame/StudioFrame.vue"
import PartPage from "@/features/studio/design/part/PartPage.vue"
import PastButton from "@/features/studio/design/frame/PastButton.vue"
import { useAutosave } from "@/features/studio/design/useAutosave"
import { provideDesign } from "@/features/studio/design/useDesign"
import CompareView from "@/features/studio/raise/compare/CompareView.vue"
import { leavePart } from "@/features/studio/raise/openPart"
import TalkBody from "@/features/studio/raise/talk/TalkBody.vue"
import { useRaised } from "@/features/studio/raise/useRaised"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useStudioNav } from "@/features/studio/store/useStudioNav"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

/** A creature being raised: what it is made of, and beside it the talk with the keeper or with the creature. What is changed by hand is written at once. */
const props = defineProps({
  /** The name of its folder. */
  creatureNameProp: { type: String, required: true },
})

const { t } = useI18n()
const studioNav = useStudioNav()
const ws = useStudioWorkspaceStore()
const creature = useStudioCreatureStore()
const catalog = useStudioCatalogStore()

registerUnsaved("studio", () => creature.dirty)

const raised = useRaised(() => props.creatureNameProp, { moved })
const design = provideDesign({ name: () => props.creatureNameProp, raised })
const { part } = design
useAutosave(raised)

const side = computed({ get: () => raised.side.value, set: raised.show })
// The conversation with the question that was chosen somewhere else comes forward.
const TALKS = { keeper: "build", trial: "try" }
watch(
  () => Object.keys(TALKS).find((kind) => wantedQuestions[raised.state.value?.[kind]?.session_id]),
  (kind) => {
    if (!kind) return
    delete wantedQuestions[raised.state.value[kind].session_id]
    raised.show(TALKS[kind])
  },
  { immediate: true },
)
const run = ref({})
const copying = ref(false)

const markOf = (talk) => (talk?.asks ? "asks" : talk?.busy ? "busy" : "")
const marks = computed(() => ({ build: markOf(raised.state.value?.keeper), try: markOf(raised.state.value?.trial) }))

const looks = computed(() => ({ creature: raised.state.value?.looks?.[""] || "", keeper: raised.state.value?.keeper?.look || "" }))
/** What the last answer of the keeper changed, as one text; null until that is known. */
const changed = computed(() => (design.units.before.value ? [...design.units.changed.value.keys()].join() : null))

function moved(name) {
  if (part.value) leavePart(name, `${part.value.kind}:${part.value.name}`)
  studioNav.openCreature(name)
}

/** Unsaved changes go along; the page follows once the server has moved it. */
async function rename(to) {
  try {
    await raiseAPI.rename(props.creatureNameProp, to)
  } catch (err) {
    ElMessage.error(err?.message || String(err))
    return false
  }
  // Also when the page was left meanwhile.
  void ws.refresh().catch(() => {})
  await raised.look()
}

/** From a part to the creature, from there to the first page. */
function goBack() {
  if (part.value) return design.close()
  if (ws.root) studioNav.openWorkspace(ws.root)
  else studioNav.openHome()
}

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
    if (made.name === props.creatureNameProp) await Promise.all([catalog.fetchAll(), raised.reload(), raised.look()])
  } catch (err) {
    ElMessage.error(err?.message || String(err))
  } finally {
    copying.value = false
  }
}

/** Run starts a session from what is on disk, so unsaved edits are saved first. */
async function onRun() {
  if (!(await raised.save())) return
  const listed = ws.creatures.find((one) => folderOf(one) === props.creatureNameProp)
  run.value = { mode: "creature", config: listed?.ref || creature.saved?.path || "" }
}

function onKeyDown(event) {
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "s") return
  event.preventDefault()
  void raised.save()
}

function onBeforeUnload(event) {
  if (!creature.dirty) return
  event.preventDefault()
  event.returnValue = ""
}

onMounted(async () => {
  window.addEventListener("keydown", onKeyDown, { capture: true })
  window.addEventListener("beforeunload", onBeforeUnload)
  await ws.hydrate()
  if (ws.isOpen) await Promise.all([catalog.fetchAll(), raised.reload()])
})
onUnmounted(() => {
  window.removeEventListener("keydown", onKeyDown, { capture: true })
  window.removeEventListener("beforeunload", onBeforeUnload)
  creature.close()
})
</script>
