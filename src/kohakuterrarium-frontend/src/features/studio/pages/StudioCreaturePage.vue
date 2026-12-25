<template>
  <div class="h-full w-full">
    <RaiseFrame v-model:side="side" :name="creature.config.name || creatureNameProp" :description="creature.config.description || ''" :rename="rename" :wide="!!part" :marks="marks" :built="built" @back="goBack">
      <template #actions>
        <KButton variant="secondary" icon="i-carbon-play" :disabled="creature.saving || !creature.saved" :title="creature.dirty ? t('studioApp.run.saveFirst') : t('studioApp.run.hint')" data-test="creature-run" @click="onRun">{{ t("studioApp.run.label") }}</KButton>
      </template>
      <template v-if="raised.state.value?.compared" #whole><CompareView :name="creatureNameProp" :raised="raised" /></template>
      <template #build><TalkBody kind="keeper" :raised="raised" /></template>
      <template #build-tools><TalkTools kind="keeper" :raised="raised" /></template>
      <template #try><TalkBody kind="trial" :raised="raised" /></template>
      <template #try-tools><TalkTools kind="trial" :raised="raised" /></template>
      <template #parts>
        <PartsAside :part="part" :saves="raised.saves.value" :differs="raised.differs.value" :copying="copying" :before-id="raised.state.value?.before || ''" :building="!!raised.state.value?.keeper?.busy" :wakes="raised.state.value?.trial?.wakes" :waking="raised.busy.value" :save="raised.save" @open="part = $event" @wake="raised.wake" @retry="raised.reload" @mend="(fault) => raised.askKeeper(t('raise.talk.mendText', { fault }))" @take-files="raised.takeFiles" @discard="raised.discard" @copy="onCopy" @run-team="(team) => (run = { mode: 'terrarium', config: team.ref })"><NeedsPart :needs="raised.state.value?.needs" :give="raised.give" /></PartsAside>
      </template>
    </RaiseFrame>
    <NewSessionDialog v-if="run.config" :mode="run.mode" :initial-config="run.config" @started="(started) => started.opened && setAppMode('terrarium')" @close="run = {}" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { copyTexts } from "@/features/catalog/packageCopy"
import { wantedQuestions } from "@/features/questions/wanted"
import NewSessionDialog from "@/features/shell/newSession/NewSessionDialog.vue"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { creatureAPI, raiseAPI } from "@/features/studio/api/api"
import { folderOf } from "@/features/studio/app/studioKinds"
import { PROJECT_REF, rememberWorkspace } from "@/features/studio/app/useStudioRoute"
import KButton from "@/features/studio/common/KButton.vue"
import PartsAside from "@/features/studio/raise/anatomy/PartsAside.vue"
import CompareView from "@/features/studio/raise/compare/CompareView.vue"
import RaiseFrame from "@/features/studio/raise/frame/RaiseFrame.vue"
import NeedsPart from "@/features/studio/raise/needs/NeedsPart.vue"
import { leavePart, takePart } from "@/features/studio/raise/openPart"
import TalkBody from "@/features/studio/raise/talk/TalkBody.vue"
import TalkTools from "@/features/studio/raise/talk/TalkTools.vue"
import { useRaised } from "@/features/studio/raise/useRaised"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useStudioNav } from "@/features/studio/store/useStudioNav"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

/** A creature being raised: the talk with it or with the keeper in the middle, what it is made of beside it. */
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
const part = ref(takePart(props.creatureNameProp))
watch(part, (id) => leavePart(props.creatureNameProp, id))
const run = ref({})
const copying = ref(false)

const markOf = (talk) => (talk?.asks ? "asks" : talk?.busy ? "busy" : "")
const marks = computed(() => ({ build: markOf(raised.state.value?.keeper), try: markOf(raised.state.value?.trial) }))

// The keeper has made it what it is, and rests.
const built = computed(() => Boolean(raised.state.value?.keeper.exists && creature.config.description && !marks.value.build))

function moved(name) {
  leavePart(name, part.value)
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

function goBack() {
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
