<template>
  <SectionShell :title="trying ? t('setup.connect') : title" :hint="trying ? '' : hint" bare>
    <template #aside><NodeScope v-if="!trying" :model-value="providers.node" :hint="t('settings.providers.targetNodeHint')" @update:model-value="providers.lookAt" /></template>
    <KButton v-if="trying && !isCompact" variant="ghost" class="self-start -ml-3" data-test="setup-section-back" @click="leave"><span class="i-carbon-arrow-left" aria-hidden="true" />{{ title }}</KButton>
    <template v-if="!trying">
      <p v-if="told" ref="toldLine" class="scroll-mt-4 m-0 flex items-start gap-2 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-control="setup.done" data-test="provider-added"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" aria-hidden="true" />{{ told }}</p>
      <LoadingLine v-if="!providers.loaded" />
      <template v-else-if="providers.have.length">
        <button v-if="providers.have.length > FEW" type="button" :class="LINK" class="self-start -ml-1 -my-2 flex items-center gap-1.5" data-test="to-ways" @click="revealAnchor('add-provider')">{{ t("providers.toMore") }}<span class="i-carbon-arrow-down" aria-hidden="true" /></button>
        <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden" data-test="providers-have">
          <div v-for="{ kind, backend, program } in providers.have" :key="backend.name" :data-place="places[backend.name]">
            <CodexEntry v-if="kind === 'codex'" :backend="backend" :node="providers.node" :again="providers.logins" :extra="ownItems(backend)" @login="signIn" @changed="providers.load" />
            <GrokEntry v-else-if="kind === 'grok'" :backend="backend" :node="providers.node" :extra="ownItems(backend)" @changed="providers.load" />
            <ProgramEntry v-else-if="kind === 'program'" :backend="backend" :program="program" :node="providers.node" :install="providers.installOf(backend.name)" :load="providers.loadPrograms" @search="providers.loadPrograms" @go-on="ways.connect(backend.name)" />
            <PackageEntry v-else-if="kind === 'package'" :backend="backend" :node="providers.node" />
            <KeyEntry v-else :backend="backend" :providers="providers" :asked="isAsked(backend.name)" :is-new="backend.name === made" :extra="ownItems(backend)" />
            <OwnForm v-if="form.shown && form.editing === backend.name" :form="form" class="px-4 pb-4" />
          </div>
        </div>
      </template>
    </template>

    <WaysToAdd v-if="providers.loaded" ref="ways" :providers="providers" :form="form" :wanted="wanted" @added="added" />

    <SettingsFold v-if="!trying && providers.onHost && hasOutage(providers.backends)" :inside="[t('settings.outage.title')]" :places="['service-outage']">
      <OutageSettings :backends="providers.backends" @saved="providers.load" />
    </SettingsFold>
  </SectionShell>
  <CodexLoginModal :open="signing" :node="providers.node" @close="signing = false" @done="signedIn" />
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch, watchEffect } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import LoadingLine from "@/design/LoadingLine.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import NodeScope from "@/features/cluster/NodeScope.vue"
import { step } from "@/features/pointing/pointing"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import OwnForm from "@/features/settings/providers/adding/OwnForm.vue"
import WaysToAdd from "@/features/settings/providers/adding/WaysToAdd.vue"
import CodexLoginModal from "@/features/settings/providers/CodexLoginModal.vue"
import { deleteProvider } from "@/features/settings/providers/deletion/deleteProvider"
import CodexEntry from "@/features/settings/providers/entries/CodexEntry.vue"
import GrokEntry from "@/features/settings/providers/entries/GrokEntry.vue"
import KeyEntry from "@/features/settings/providers/entries/KeyEntry.vue"
import PackageEntry from "@/features/settings/providers/entries/PackageEntry.vue"
import ProgramEntry from "@/features/settings/providers/entries/ProgramEntry.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import OutageSettings from "@/features/settings/providers/OutageSettings.vue"
import { hasOutage } from "@/features/settings/providers/outage"
import { useOwnProvider } from "@/features/settings/providers/useOwnProvider"
import { isOwn } from "@/features/settings/providers/useProviders"
import { LINK } from "@/features/accounts/hosts/fields/styles"
import { useDensity } from "@/platform/device/useDensity"
import { useInnerPage } from "@/state/settings/innerPage"
import { askedAnchor, revealAnchor } from "@/state/settings/settingsNav"
import { backToAsker, backToBefore, connecting, leaveConnecting, loadSetup } from "@/state/setup/state"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * Settings → Providers: each that is there once, with its state, what is left of it and its next
 * step; then, always open, what else can be connected. While one is tried only that is shown.
 */
const props = defineProps({
  providers: { type: Object, required: true }, // of `useProviders`
  title: { type: String, required: true },
  hint: { type: String, default: "" },
})

// So many stand above the list without hiding it.
const FEW = 2
const { t } = useI18n()
const { isCompact } = useDensity()
const form = useOwnProvider(props.providers, (name) => backToAsker() || added({ text: t("providers.added", { name }), name }))
loadSetup()
// Whoever connects something elsewhere changes what is still offered here.
useServerChanged(["settings", "packages"], loadSetup)

const ways = ref(null)
const trying = computed(() => Boolean(ways.value?.trying))
/** Out of an attempt to the list, and from there to where somebody was led from. */
const leave = () => (trying.value ? ways.value.back() : backToBefore() || leaveConnecting())
useInnerPage({
  title: () => (trying.value ? t("setup.connect") : ""),
  back: leave,
  isOpen: () => isCompact.value && (trying.value || connecting.value),
  levels: () => (trying.value && connecting.value ? 2 : 1),
})
onBeforeUnmount(leaveConnecting)

// What was added last: a line that says so, and the name of one's own that is new.
const told = ref("")
const toldLine = ref(null)
const made = ref("")
async function added({ text, name = "" }) {
  leaveConnecting()
  told.value = text
  made.value = name
  wanted.value = ""
  await props.providers.load()
  props.providers.loadPrograms()
  await nextTick()
  toldLine.value?.scrollIntoView({ block: "start" })
}
watch(trying, (now) => now && (told.value = ""))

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
const KEY = "key.edit:"
const FORM = ["provider.add", "provider.name", "provider.kind", "provider.address", "provider.save"]
// The way to add one that stands open: `address`, `key:ID` of a company, or none.
const wanted = ref("")

const led = ref("")
const isAsked = (name) => led.value === name || step.value?.control === KEY + name
watchEffect(() => {
  if (FORM.includes(step.value?.control)) wanted.value = "address"
})
watch(
  [askedAnchor, () => props.providers.loaded],
  ([anchor, loaded]) => {
    if (!anchor || !loaded) return
    const [kind, name] = anchor.split(":")
    if (kind === "own-providers") wanted.value = "address"
    else if (kind !== "provider") return
    else if (isHere(name)) led.value = name
    else wanted.value = `key:${name}`
    askedAnchor.value = ""
  },
  { immediate: true },
)

// ───────── One's own ─────────

function ownItems(backend) {
  if (!isOwn(backend) || !props.providers.onHost) return []
  return [
    { id: "edit", label: t("common.edit"), run: () => form.open(backend) },
    { id: "remove", label: t("settings.providers.removeProvider"), run: () => remove(backend) },
  ]
}

let closed = false
let asking = false
// The question belongs to this page: it goes with it, also when the layout changes.
onBeforeUnmount(() => {
  closed = true
  if (asking) ElMessageBox.close()
})
async function remove(backend) {
  const { name } = backend
  asking = true
  const deleted = await deleteProvider(t, name, () => !closed, nameOf(backend, t))
  asking = false
  if (!deleted) return
  if (form.editing === name) form.close()
  await props.providers.load()
}
</script>
