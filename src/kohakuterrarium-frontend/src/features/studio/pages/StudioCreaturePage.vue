<template>
  <div class="h-full w-full">
    <StudioFrame v-model:side="side" :name="title" :above="member && teamTitle" :within="part?.name || ''" :rename="rename" :forward="raised.forward.value" :marks="marks" :changed="changed" @back="goBack" @up="design.close()" @top="openMember('')">
      <template #face
        ><LookFace :id="looks.creature" :size="28" chosen><span :class="icon" /></LookFace
      ></template>
      <template #actions="{ narrow }">
        <PastButton v-if="!part && (isWhole || creature.saved)" :small="narrow" />
        <button v-if="!(narrow && part)" type="button" class="h-9 px-4 tight:px-3 rounded-lg flex items-center gap-1.5 kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!!creatureNameProp && !creature.saved" :title="t('studioApp.run.hint')" :aria-label="t('studioApp.run.label')" data-control="studio.run" data-test="creature-run" @click="onRun">
          <span class="i-carbon-chat-launch" aria-hidden="true" /><span class="st-word">{{ t(narrow ? "studioApp.run.short" : "studioApp.run.label") }}</span>
        </button>
        <MoreButton v-if="!part && !member" :name="title" class="!w-9 !h-9" data-test="creature-more" @click="openMenu($event, thing)" />
      </template>
      <template v-if="raised.state.value?.compared && !raised.state.value.compared.without" #whole><CompareView :name="wholeOf(at())" :raised="raised" /></template>
      <template #design>
        <TeamDesign v-if="isWhole" @open="openMember" />
        <MemberAway v-else-if="isAway" />
        <LoadingLine v-else-if="!folder" class="p-6" />
        <template v-else>
          <DesignNotes :copying="copying" @copy="onCopy" />
          <template v-if="creature.saved">
            <PartPage v-if="part" :key="`${design.place.value.id}/${part.kind}:${part.name}`" :row="part" />
            <CreatureDesign v-else :key="design.place.value.id" />
          </template>
        </template>
      </template>
      <template #build-face
        ><LookFace :id="looks.keeper" :size="32" chosen><span class="i-carbon-tools" /></LookFace
      ></template>
      <template #try-face
        ><LookFace :id="looks.creature" :size="32" chosen><span :class="icon" /></LookFace
      ></template>
      <template #build="{ narrow }"><TalkBody kind="keeper" :raised="raised" :seen="part?.name || title" :alone="narrow" /></template>
      <template #try="{ narrow }"><TalkBody kind="trial" :raised="raised" :member="member" :about="about" :alone="narrow" /></template>
    </StudioFrame>
    <ThingMenu :menu="menu" here @close="menu = null" @deleted="goBack" @renamed="raised.look()" />
    <NewSessionDialog v-if="run.config" :mode="run.mode" :initial-config="run.config" @started="(started) => started.opened && setAppMode('terrarium')" @close="run = {}" />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import LoadingLine from "@/design/LoadingLine.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import { wantedQuestions } from "@/state/waiting/wanted"
import LookFace from "@/features/looks/figure/LookFace.vue"
import NewSessionDialog from "@/features/newSession/NewSessionDialog.vue"
import { setAppMode } from "@/state/tabs/useAppMode"
import { creatureAPI, raiseAPI } from "@/features/studio/store/api"
import { CREATURE_ICON, TERRARIUM_ICON, folderOf, teamFolderOf } from "@/features/studio/app/studioKinds"
import { PROJECT_REF, rememberWorkspace } from "@/state/tabs/useStudioRoute"
import CreatureDesign from "@/features/studio/design/creature/CreatureDesign.vue"
import DesignNotes from "@/features/studio/design/DesignNotes.vue"
import MoreButton from "@/features/studio/thing/MoreButton.vue"
import ThingMenu from "@/features/studio/thing/ThingMenu.vue"
import { creatureThing, teamThing, useThingMenu } from "@/features/studio/thing/useThingMenu"
import StudioFrame from "@/features/studio/design/frame/StudioFrame.vue"
import PartPage from "@/features/studio/design/part/PartPage.vue"
import PastButton from "@/features/studio/design/frame/PastButton.vue"
import MemberAway from "@/features/studio/design/team/MemberAway.vue"
import TeamDesign from "@/features/studio/design/team/TeamDesign.vue"
import { useTeam } from "@/features/studio/design/team/useTeam"
import { useAutosave } from "@/features/studio/design/useAutosave"
import { provideDesign } from "@/features/studio/design/useDesign"
import { wholeOf } from "@/features/studio/raise/address"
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

/** A creature or a team being raised: what it is made of, and beside it the talk with the keeper or with itself. What is changed by hand is written at once. */
const props = defineProps({
  /** The name of the folder of a creature by itself, "" for a team. */
  creatureNameProp: { type: String, required: true },
  /** That of a team. */
  team: { type: String, default: "" },
  /** Which creature of the team is open, "" for the whole team. */
  member: { type: String, default: "" },
})

const { t } = useI18n()
const studioNav = useStudioNav()
const ws = useStudioWorkspaceStore()
const creature = useStudioCreatureStore()
const catalog = useStudioCatalogStore()

registerUnsaved("studio", () => creature.dirty)

/** What `raiseAPI` calls what is open. */
const at = () => (props.team ? { of: "teams", name: props.team, member: props.member } : props.creatureNameProp)
const isWhole = computed(() => !!props.team && !props.member)
const row = computed(() => raised.state.value?.members?.find((one) => one.name === props.member))
/** The folder of the creature that is open, "" for none. */
const folder = computed(() => (props.team ? row.value?.creature || "" : props.creatureNameProp))
const isAway = computed(() => !!row.value && !row.value.creature)

const raised = useRaised(at, { folder: () => folder.value, moved, became })
const together = useTeam({ name: at, raised })
const design = provideDesign({ name: at, folder: () => folder.value, raised, team: together })
const { part } = design
useAutosave(raised)

const teamTitle = computed(() => together.facts.value?.name || props.team)
const title = computed(() => (isWhole.value ? teamTitle.value : raised.title.value))
const icon = computed(() => (isWhole.value ? TERRARIUM_ICON : CREATURE_ICON))
const about = computed(() => (isWhole.value ? together.facts.value?.description : creature.config.description) || "")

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
const { menu, open: openMenu } = useThingMenu()
/** What is open, for its menu. */
const thing = computed(() => {
  const name = props.team || props.creatureNameProp
  const [rows, nameOf, asThing] = props.team ? [ws.summary?.terrariums, teamFolderOf, teamThing] : [ws.creatures, folderOf, creatureThing]
  const listed = rows?.find((one) => nameOf(one) === name)
  return { ...asThing(listed || { name, folder: name }), title: title.value }
})
const run = ref({})
const copying = ref(false)

const markOf = (talk) => (talk?.asks ? "asks" : talk?.busy ? "busy" : "")
const marks = computed(() => ({ build: markOf(raised.state.value?.keeper), try: markOf(raised.state.value?.trial) }))

const looks = computed(() => ({ creature: (!isWhole.value && raised.state.value?.looks?.[props.member]) || "", keeper: raised.state.value?.keeper?.look || "" }))
/** What the last answer of the keeper changed, as one text; null until that is known. */
const changed = computed(() => {
  if (isWhole.value) return raised.state.value ? [together.added.value, together.left.value, together.rewired.value ? "talk" : ""].join() : null
  return design.units.before.value ? [...design.units.changed.value.keys()].join() : null
})

/** The same page goes on under another name. */
function moved(name) {
  if (props.team) return studioNav.openTeam(name, { member: props.member, goesOn: true })
  if (part.value) leavePart(name, `${part.value.kind}:${part.value.name}`)
  studioNav.goOnAsCreature(name)
}

/** The same page goes on with the team that a creature became, or with the creature that a team is again. */
async function became(where, first) {
  if (typeof where === "string") return studioNav.goOnAsCreature(where)
  // Whoever opened a creature that is in a team sees that one.
  const members = first ? (await raiseAPI.look(where).catch(() => null))?.members : null
  const member = members?.find((one) => one.creature === props.creatureNameProp)?.name || ""
  studioNav.openTeam(where.name, { member, goesOn: true })
}

const openMember = (name) => studioNav.openTeam(props.team, { member: name })
let renaming = false
// A member that left.
watch(
  () => !!props.member && !!raised.state.value?.members && !row.value,
  (gone) => gone && !renaming && openMember(""),
)
watch(folder, async (now) => {
  // It goes on under another name, with what is typed.
  if (now && creature.name === now) return
  await raised.save()
  await raised.reload()
})

/** Unsaved changes go along; the page follows once the server has moved it. */
async function rename(to) {
  try {
    if (props.member) return await renameMember(to)
    await raiseAPI.rename(wholeOf(at()), to)
  } catch (err) {
    ElMessage.error(err?.message || String(err))
    return false
  }
  // Also when the page was left meanwhile.
  void ws.refresh().catch(() => {})
  await raised.look()
}

async function renameMember(to) {
  await raised.save()
  renaming = true
  try {
    const { name } = await raiseAPI.renameMember(wholeOf(at()), props.member, to)
    void ws.refresh().catch(() => {})
    await raised.look()
    openMember(name)
    await nextTick()
  } finally {
    renaming = false
  }
}

/** From a part to the creature, from there to its team, and then to the first page. */
function goBack() {
  if (part.value) return design.close()
  if (props.member) return openMember("")
  if (ws.root) studioNav.openWorkspace(ws.root)
  else studioNav.openHome()
}

/** Open a copy in the user's own project; what is typed until it is open goes with it. */
async function onCopy() {
  copying.value = true
  const { done } = copyTexts(ws.summary?.package)
  try {
    const made = await raised.goOnAsCopy(async () => {
      const copy = await creatureAPI.copy(creature.name)
      await ws.open(PROJECT_REF)
      return copy
    })
    rememberWorkspace(PROJECT_REF)
    ElMessage.success(t(done, { name: made.name }))
    studioNav.openCreature(made.name, { workspace: made.root })
    // Under another name it is another page.
    if (made.name === props.creatureNameProp) await Promise.all([catalog.fetchAll(), raised.look()])
  } catch (err) {
    ElMessage.error(err?.message || String(err))
  } finally {
    copying.value = false
  }
}

/** Run starts a session from what is on disk, so unsaved edits are saved first. */
async function onRun() {
  if (!(await raised.save())) return
  if (props.team) {
    const listed = ws.summary?.terrariums?.find((one) => teamFolderOf(one) === props.team)
    run.value = { mode: "terrarium", config: listed?.ref || `${ws.root}/terrariums/${props.team}` }
    return
  }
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
