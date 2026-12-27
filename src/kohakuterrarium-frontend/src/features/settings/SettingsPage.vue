<template>
  <div class="kt-v2 settings-page">
    <SettingsLayout :groups="groups" :model-value="activeTab" :reveal-request="revealRequest" :elsewhere="elsewhere" device @update:model-value="selectSection">
      <template #face="{ entry }"><slot name="face" :entry="entry" /></template>
      <template v-for="section in activeSections" :key="section.id">
        <!-- ════════════════════════ Registered (non-inline) sections ════════════════════════ -->
        <SectionShell v-if="!section.inline" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <component :is="section.component" :active="true" />
        </SectionShell>

        <ProvidersSection v-if="section.id === 'providers'" :providers="providers" :title="sectionTitle(section)" :hint="sectionHint(section)" />

        <SectionShell v-if="section.id === 'modules'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <ModuleSettings data-place="modules" />
        </SectionShell>

        <!-- ════════════════════════ Models ════════════════════════ -->
        <ModelsSection v-if="section.id === 'models'" data-place="models" :title="sectionTitle(section)" :hint="sectionHint(section)" :backends="providers.backends" @configure="configureProvider" />

        <!-- ════════════════════════ MCP Servers ════════════════════════ -->
        <McpSection v-if="section.id === 'mcp'" :title="sectionTitle(section)" :hint="sectionHint(section)" @not-loaded="sayNotLoaded" />

        <!-- ════════════════════════ Account ════════════════════════ -->
        <SectionShell v-if="section.id === 'account'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <div class="flex flex-col gap-6">
            <PeopleSwitch v-if="auth.mayChangeHost" />
            <AccountSection v-if="auth.currentUser" data-place="account" />
          </div>
        </SectionShell>

        <!-- ════════════════════════ Sites (lab cluster) ════════════════════════ -->
        <SectionShell v-if="section.id === 'sites'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <template #aside><LessonEntry id="machines" /></template>
          <SitesPane />
        </SectionShell>

        <!-- ════════════════════════ Agent runtime: sessions + drives ════════════════════════ -->
        <BehaviourSection v-if="section.id === 'runtime'" />

        <!-- ════════════════════════ Software: version, updates, install details ════════════════════════ -->
        <SoftwareSection v-if="section.id === 'software'" />

        <ComputerSection v-if="section.id === 'computer'" />

        <!-- ════════════════════════ Files: where they are, what may go ════════════════════════ -->
        <FilesSection v-if="section.id === 'storage'" />

        <AuditSection v-if="section.id === 'audit'" data-place="audit" :title="sectionTitle(section)" :hint="sectionHint(section)" />

        <!-- ════════════════════════ Appearance ════════════════════════ -->
        <AppearanceSection v-if="section.id === 'appearance'" />
        <NotificationsSection v-if="section.id === 'notifications'" />
        <VoiceSection v-if="section.id === 'voice'" />
        <DesktopAppSettings v-if="section.id === 'desktop'" />
        <StartupSection v-if="section.id === 'startup'" />
        <RemoteSection v-if="section.id === 'remote'" />
      </template>
    </SettingsLayout>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import AccountSection from "@/features/accounts/people/AccountSection.vue"
import PeopleSwitch from "@/features/accounts/people/PeopleSwitch.vue"
import BehaviourSection from "@/features/settings/behaviour/BehaviourSection.vue"
import ModuleSettings from "@/features/settings/modules/ModuleSettings.vue"
import FilesSection from "@/features/settings/storage/FilesSection.vue"
import AuditSection from "@/features/settings/audit/AuditSection.vue"
import DesktopAppSettings from "@/features/settings/sections/DesktopAppSettings.vue"
import { onShownAgain } from "@/design/settings/useSectionLoad"
import ProvidersSection from "@/features/settings/providers/ProvidersSection.vue"
import { HOST, useProviders } from "@/features/settings/providers/useProviders"
import { cameBack } from "@/state/setup/state"
import McpSection from "@/features/settings/mcp/McpSection.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import AppearanceSection from "@/features/settings/sections/AppearanceSection.vue"
import ModelsSection from "@/features/settings/sections/ModelsSection.vue"
import NotificationsSection from "@/features/settings/sections/NotificationsSection.vue"
import VoiceSection from "@/features/settings/sections/VoiceSection.vue"
import SettingsLayout from "@/features/settings/layout/SettingsLayout.vue"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import SitesPane from "@/features/settings/sections/SitesPane.vue"
import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import RemoteSection from "@/features/settings/remote/RemoteSection.vue"
import StartupSection from "@/features/settings/startup/StartupSection.vue"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import SoftwareSection from "@/features/settings/software/SoftwareSection.vue"
import { useDensity } from "@/platform/device/useDensity"
import { LOOSE, score } from "@/features/find/match"
import { usePlaces } from "@/features/find/places"
import { useAuthStore } from "@/platform/hosts/auth"
import { activeSection, askedAnchor, leadTo, selectSection, whereIs } from "@/state/settings/settingsNav"
import { visibleSettingsGroups } from "@/state/settings/settingsSectionRegistry"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import "@/platform/i18n/settingsTexts"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { lazyView } from "@/platform/pageVersion/lazyView"

const ComputerSection = lazyView(() => import("@/features/settings/computer/ComputerSection.vue"), {
  prefetch: false,
})

const auth = useAuthStore()

const { t } = useI18n()
const { isCompact } = useDensity()
const props = defineProps({
  section: { type: String, default: "" },
  sectionRequest: { type: Number, default: 0 },
})

registerBuiltinSettingsSections()
const serverStart = useServerStartStore()
serverStart.follow()
onShownAgain(serverStart.follow)
const places = usePlaces()
void places.load()
const isSettings = (entry) => entry.id === "place:settings"
/** Pages, Gems and the like that answer a search here. */
function elsewhere(text) {
  const entries = [...places.gems.value, ...places.pages.value, places.invite.value].filter((entry) => !isSettings(entry) && score(entry, text) > LOOSE)
  return entries.sort((a, b) => score(b, text) - score(a, text))
}
const groups = computed(() => visibleSettingsGroups())
const sections = computed(() => groups.value.flatMap((group) => group.sections))
const currentSection = computed(() => sections.value.find((section) => section.id === activeSection.value) || sections.value[0] || null)
const activeTab = computed(() => currentSection.value?.id || "")
const activeSections = computed(() => (currentSection.value ? [currentSection.value] : []))
const emit = defineEmits(["section-applied"])
const revealRequest = ref(0)
let appliedSectionRequest = null
watch(
  () => [props.section, props.sectionRequest, sections.value.map((s) => s.id).join("|")],
  () => {
    const request = JSON.stringify([props.section, props.sectionRequest])
    const { section, anchor } = whereIs(props.section)
    if (request !== appliedSectionRequest && sections.value.some((s) => s.id === section)) {
      selectSection(section)
      if (anchor) leadTo(anchor)
      appliedSectionRequest = request
      revealRequest.value += 1
      emit("section-applied", { section: props.section, request: props.sectionRequest })
    }
  },
  { immediate: true },
)

const sectionTitle = (section) => (section.labelKey ? t(section.labelKey) : section.label)
const sectionHint = (section) => (section.descriptionKey ? t(section.descriptionKey) : section.description)

const providers = useProviders()

/** Lead to the provider `name`, or to the way to add it. */
function configureProvider(name) {
  providers.lookAt(HOST)
  selectSection("providers")
  askedAnchor.value = `provider:${name}`
}

/** Tell why a list stays empty; an account that may not read it is told by the page. */
function sayNotLoaded(err) {
  if (err?.response?.status !== 403) ElMessage.error(t("settings.listNotLoaded", { error: apiErrorDetail(err) }))
}

onMounted(providers.load)
// A page that was loaded anew goes on where the user was.
onMounted(cameBack)
useServerChanged(["settings", "packages"], providers.load)
</script>

<style>
.settings-page [data-place] {
  scroll-margin-top: 1rem;
}
.settings-page [data-place].kt-place-shown {
  border-radius: 0.75rem;
  outline: 2px solid var(--el-color-primary);
  outline-offset: 6px;
}
.settings-page .provider-row[data-place].kt-place-shown {
  outline-offset: -2px;
}
</style>

<style scoped>
/* ── Page-level flex chain ──
   The page is a non-scrolling flex column: header stays fixed, tabs fill
   the remaining viewport, and each tab pane manages its OWN scroll region.
   The Models tab in particular fills exactly the remaining space — no
   outer page scroll, only scrolling inside the preset list / editor. */
.settings-page {
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

/* The layout's content column scrolls; a pane only needs its natural height. */
.settings-pane {
  padding-bottom: 1rem;
}
</style>
