<template>
  <AddProvider v-if="connecting" :providers="providers" :form="form" :title="title" :wanted="wanted" :start="starting" @added="added" />
  <SectionShell v-else :title="title" :hint="hint" bare>
    <template #aside><NodeScope :model-value="providers.node" :hint="t('settings.providers.targetNodeHint')" @update:model-value="providers.lookAt" /></template>
    <div class="flex flex-col items-start gap-3" data-place="first-model">
      <KButton variant="primary" class="tight:[@media(pointer:coarse)]:!h-11 tight:[@media(pointer:coarse)]:!px-4" data-control="provider.new" data-test="provider-new" @click="connectModel()"><span class="i-carbon-add" aria-hidden="true" />{{ t("setup.connect") }}</KButton>
      <p v-if="told" class="m-0 flex items-start gap-2 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-control="setup.done" data-test="provider-added"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" aria-hidden="true" />{{ told }}</p>
    </div>

    <LoadingLine v-if="!providers.loaded" />
    <p v-else-if="!providers.have.length" class="m-0 kt-text-body text-warm-500" data-test="providers-none">{{ t("providers.none") }}</p>
    <div v-else class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden" data-test="providers-have">
      <div v-for="{ kind, backend, program } in providers.have" :key="backend.name" :data-place="places[backend.name]">
        <CodexEntry v-if="kind === 'codex'" :backend="backend" :node="providers.node" :again="providers.logins" :extra="ownItems(backend)" @login="signIn" @changed="providers.load" />
        <GrokEntry v-else-if="kind === 'grok'" :backend="backend" :node="providers.node" :extra="ownItems(backend)" @changed="providers.load" />
        <ProgramEntry v-else-if="kind === 'program'" :backend="backend" :program="program" :install="providers.installOf(backend.name)" :load="providers.loadPrograms" @search="providers.loadPrograms" @go-on="goOn(backend.name)" />
        <PackageEntry v-else-if="kind === 'package'" :backend="backend" />
        <KeyEntry v-else :backend="backend" :providers="providers" :asked="isAsked(backend.name)" :is-new="backend.name === made" :extra="ownItems(backend)" />
        <OwnForm v-if="form.shown && form.editing === backend.name" :form="form" class="px-4 pb-4" />
      </div>
    </div>

    <SettingsFold v-if="providers.onHost && hasOutage(providers.backends)" :inside="[t('settings.outage.title')]" :places="['service-outage']">
      <OutageSettings :backends="providers.backends" @saved="providers.load" />
    </SettingsFold>
  </SectionShell>
  <CodexLoginModal :open="signing" :node="providers.node" @close="signing = false" @done="signedIn" />
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch, watchEffect } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import LoadingLine from "@/design/LoadingLine.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import NodeScope from "@/features/cluster/NodeScope.vue"
import { step } from "@/features/pointing/pointing"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import AddProvider from "@/features/settings/providers/adding/AddProvider.vue"
import OwnForm from "@/features/settings/providers/adding/OwnForm.vue"
import CodexLoginModal from "@/features/settings/providers/CodexLoginModal.vue"
import { deleteProvider } from "@/features/settings/providers/deletion/deleteProvider"
import CodexEntry from "@/features/settings/providers/entries/CodexEntry.vue"
import GrokEntry from "@/features/settings/providers/entries/GrokEntry.vue"
import KeyEntry from "@/features/settings/providers/entries/KeyEntry.vue"
import PackageEntry from "@/features/settings/providers/entries/PackageEntry.vue"
import ProgramEntry from "@/features/settings/providers/entries/ProgramEntry.vue"
import OutageSettings from "@/features/settings/providers/OutageSettings.vue"
import { hasOutage } from "@/features/settings/providers/outage"
import { useOwnProvider } from "@/features/settings/providers/useOwnProvider"
import { isOwn } from "@/features/settings/providers/useProviders"
import { askedAnchor } from "@/state/settings/settingsNav"
import { connecting, connectModel, loadSetup } from "@/state/setup/state"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Settings → Providers: the way to add one, then each that is there once, with its state, what is
 * left of it and its next step. While `connecting` the ways to add one stand in its place.
 */
const props = defineProps({
  providers: { type: Object, required: true }, // of `useProviders`
  title: { type: String, required: true },
  hint: { type: String, default: "" },
})

const { t } = useI18n()
const form = useOwnProvider(props.providers)
loadSetup()

// What was added last: a line that says so, and the name of one's own that is new.
const told = ref("")
const made = ref("")
function added({ text, name = "" }) {
  told.value = text
  made.value = name
  props.providers.load()
  props.providers.loadPrograms()
}

watch(connecting, (adding) => {
  if (adding) told.value = ""
  else wanted.value = starting.value = ""
})

const signing = ref(false)
const signIn = () => (signing.value = true)
function signedIn() {
  signing.value = false
  props.providers.signedIn()
}

// ───────── Where a link or a guide leads ─────────

/** Other names of the first row of a kind, for a link to that kind. */
const places = computed(() => {
  const found = {}
  for (const { kind, backend } of props.providers.have) {
    const place = { codex: "subscriptions", grok: "subscriptions", program: "package-providers", package: "package-providers" }[kind]
    if (place && !Object.values(found).includes(place)) found[backend.name] = place
  }
  return found
})
const isHere = (name) => props.providers.have.some((one) => one.backend.name === name)
const [KEY, SETUP] = ["key.edit:", "setup."]
const WAYS = ["setup.way:", "setup.use:"]
const FORM = ["provider.add", "provider.name", "provider.kind", "provider.address", "provider.save"]
// The way of adding that stands open: `key`, `address`, or none.
const wanted = ref("")
// The program whose last step, an answer of a model, begins at once.
const starting = ref("")
function goOn(name) {
  starting.value = name
  connectModel()
}
function add(way = "") {
  wanted.value = way
  connecting.value = true
}

const led = ref("")
const isAsked = (name) => led.value === name || step.value?.control === KEY + name
watchEffect(() => {
  const control = step.value?.control || ""
  const lacks = control.startsWith(KEY) && !isHere(control.slice(KEY.length))
  // The steps after a way may end here, at the line that says what was added.
  const guided = WAYS.some((way) => control.startsWith(way)) || (control.startsWith(SETUP) && !told.value)
  if (!props.providers.loaded) return
  if (lacks || control === "keys.unfold") add("key")
  else if (FORM.includes(control)) add("address")
  else if (guided) connecting.value = true
})
watch(
  [askedAnchor, () => props.providers.loaded],
  ([anchor, loaded]) => {
    if (!anchor || !loaded) return
    const [kind, name] = anchor.split(":")
    if (kind === "provider" && isHere(name)) led.value = name
    else if (kind === "provider") {
      add("key")
      if (props.providers.lacking.some((one) => one.name === name)) props.providers.editKey(name)
    } else if (kind === "keys") add("key")
    else if (kind === "own-providers") add("address")
    else if (kind === "subscriptions" && !Object.values(places.value).includes(kind)) add()
    else return
    askedAnchor.value = ""
  },
  { immediate: true },
)

// ───────── One's own ─────────

function ownItems(backend) {
  if (!isOwn(backend) || !props.providers.onHost) return []
  return [
    { id: "edit", label: t("common.edit"), run: () => form.open(backend) },
    { id: "remove", label: t("settings.providers.removeProvider"), run: () => remove(backend.name) },
  ]
}

let closed = false
let asking = false
// The question belongs to this page: it goes with it, also when the layout changes.
onBeforeUnmount(() => {
  closed = true
  if (asking) ElMessageBox.close()
})
async function remove(name) {
  asking = true
  const deleted = await deleteProvider(t, name, () => !closed)
  asking = false
  if (!deleted) return
  if (form.editing === name) form.close()
  await props.providers.load()
}
</script>
