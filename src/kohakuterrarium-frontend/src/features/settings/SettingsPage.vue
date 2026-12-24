<template>
  <div class="kt-v2 settings-page">
    <SettingsLayout :groups="groups" :model-value="activeTab" :reveal-request="revealRequest" :elsewhere="elsewhere" device @update:model-value="selectSection">
      <template #face="{ entry }"><slot name="face" :entry="entry" /></template>
      <template v-for="section in activeSections" :key="section.id">
        <!-- ════════════════════════ Registered (non-inline) sections ════════════════════════ -->
        <SectionShell v-if="!section.inline" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <component :is="section.component" :active="true" />
        </SectionShell>

        <!-- ════════════════════════ Providers (custom backends) ════════════════════════ -->
        <SectionShell v-if="section.id === 'providers'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <template #aside><NodeScope v-if="!connecting" v-model="providerNode" /></template>
          <ConnectPart v-if="connecting" />
          <div v-else class="flex flex-col gap-4">
            <ConnectedGroup v-if="providerNode === '_host'" />
            <section v-if="oauthBackends.length" class="kt-v2-card p-4 provider-section" data-place="subscriptions" data-provider-section="oauth">
              <h3 class="provider-section-title">{{ t("settings.providers.oauthTitle") }}</h3>
              <p class="provider-section-hint">{{ t("settings.providers.oauthHint") }}</p>
              <OAuthProviderRow v-for="backend in oauthBackends" :key="backend.name" :backend="backend" :node="providerNode" @login="runCodexLogin" />
            </section>
            <AccountUsagePanel :key="logins" data-place="usage" :node="providerNode" :active="true" @login="runCodexLogin" />
            <section class="kt-v2-card p-4 provider-section" data-place="keys" data-provider-section="keys">
              <h3 class="provider-section-title">{{ t("settings.providers.keysTitle") }}</h3>
              <div class="provider-section-hint flex items-start justify-between gap-3">
                <p class="min-w-0 break-words">{{ keysPlace ? t("settings.keys.storageHint", { place: keysPlace }) : t("settings.keys.inKeychain") }}</p>
                <button v-if="foldableKeyCount" type="button" class="provider-fold-toggle" :aria-expanded="showUnconfiguredKeys" :aria-label="foldToggleLabel" :title="foldToggleLabel" data-control="keys.unfold" data-test="keys-fold-toggle" @click="showUnconfiguredKeys = !showUnconfiguredKeys">
                  <span class="w-4 h-4" :class="showUnconfiguredKeys ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
                </button>
              </div>
              <template v-for="backend in shownKeyBackends" :key="backend.name">
                <ProviderKeyRow v-model="keyInput" :backend="backend" :editing="editingKey === backend.name" @edit="startEditKey(backend.name)" @save="saveKey(backend.name)" @cancel="editingKey = ''" @delete="deleteKey(backend.name)" />
                <ProviderLook :look="looks[backend.name]" />
                <QwenEndpoint v-if="backend.built_in && backend.name === 'qwen' && providerNode === '_host'" :backend="backend" @saved="loadBackends" />
              </template>
            </section>
            <section v-if="packageBackends.length" class="kt-v2-card p-4 provider-section" data-place="package-providers" data-provider-section="package">
              <h3 class="provider-section-title">{{ t("settings.providers.packageTitle") }}</h3>
              <p class="provider-section-hint">{{ t("settings.providers.packageHint") }}</p>
              <PackageProviderRow v-for="backend in packageBackends" :key="backend.name" :backend="backend" />
            </section>
            <section class="kt-v2-card p-4 provider-section" data-place="own-providers" data-provider-section="custom">
              <div class="flex items-center justify-between gap-3">
                <h3 class="provider-section-title">{{ t("settings.providers.customTitle") }}</h3>
                <el-button size="small" data-control="provider.add" @click="toggleBackendForm">{{ showBackendForm ? t("common.cancel") : t("settings.providers.addCustom") }}</el-button>
              </div>
              <p class="provider-section-hint">{{ t("settings.providers.customHint") }}</p>
              <p v-if="!customBackends.length && !showBackendForm" class="kt-text-caption text-warm-400 py-4">{{ t("settings.providers.noCustom") }}</p>
              <div v-for="backend in customBackends" :key="backend.name" class="custom-provider-entry">
                <component :is="isOAuthBackend(backend) ? OAuthProviderRow : ProviderKeyRow" v-model="keyInput" :backend="backend" :is-new="backend.name === justSaved" :node="providerNode" :editing="editingKey === backend.name" @login="runCodexLogin" @edit="startEditKey(backend.name)" @save="saveKey(backend.name)" @no-key="saveKey(backend.name, NO_KEY)" @cancel="editingKey = ''" @delete="deleteKey(backend.name)">
                  <template #actions>
                    <el-button v-if="backend.base_url && providerNode === '_host'" size="small" data-look :loading="looks[backend.name]?.busy" @click="testBackend(backend.name)">{{ t("settings.providers.look") }}</el-button>
                    <el-button size="small" @click="startEditBackend(backend)">{{ t("common.edit") }}</el-button>
                    <el-button size="small" :aria-label="t('settings.providers.removeProvider')" @click="deleteBackend(backend.name)"><span class="i-carbon-trash-can" /></el-button>
                  </template>
                </component>
                <ProviderLook :look="looks[backend.name]" />
                <div v-if="showBackendForm && editingBackendName === backend.name" class="border-t border-warm-100 dark:border-warm-800 py-3">
                  <BackendForm :form="backendForm" :native-tool-catalog="nativeToolCatalog" :is-editing="true" @save="saveBackend" @cancel="closeBackendForm" @update-field="onBackendFormUpdate" />
                </div>
              </div>
              <div v-if="showBackendForm && !editingBackendName" class="mt-4 pt-3 border-t border-warm-100 dark:border-warm-800">
                <BackendForm :form="backendForm" :native-tool-catalog="nativeToolCatalog" :is-editing="false" @save="saveBackend" @cancel="closeBackendForm" @update-field="onBackendFormUpdate" />
              </div>
            </section>
            <SettingsFold v-if="providerNode === '_host' && hasOutage(backends)" :inside="[t('settings.outage.title')]" :places="['service-outage']">
              <OutageSettings :backends="backends" @saved="loadBackends" />
            </SettingsFold>
          </div>
        </SectionShell>

        <SectionShell v-if="section.id === 'modules'" :title="sectionTitle(section)" :hint="sectionHint(section)">
          <ModuleSettings data-place="modules" />
        </SectionShell>

        <!-- ════════════════════════ Models ════════════════════════ -->
        <ModelsSection v-if="section.id === 'models'" data-place="models" :title="sectionTitle(section)" :hint="sectionHint(section)" :backends="backends" @configure="configureDiscovery" />

        <!-- ════════════════════════ MCP Servers ════════════════════════ -->
        <SectionShell v-if="section.id === 'mcp'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <div class="flex flex-col gap-3" data-place="mcp">
            <div v-for="server in mcpServers" :key="server.name" class="kt-v2-card p-4">
              <div class="flex flex-wrap items-center gap-2 mb-2">
                <span class="font-medium text-warm-700 dark:text-warm-300 break-all">{{ server.name }}</span>
                <span class="kt-text-caption px-1.5 py-0.5 rounded bg-sapphire/15 text-sapphire dark:text-sapphire-light font-mono">{{ server.transport }}</span>
                <div class="ml-auto tight:ml-0 tight:basis-full flex gap-2 [&>.el-button]:!ml-0">
                  <el-button size="small" plain @click="openMCPEdit(server)">
                    <span class="i-carbon-edit mr-1" />
                    {{ t("common.edit") }}
                  </el-button>
                  <el-popconfirm :title="t('settings.mcp.deleteConfirm')" @confirm="removeMCPServer(server.name)">
                    <template #reference>
                      <el-button size="small" type="danger" plain>{{ t("common.remove") }}</el-button>
                    </template>
                  </el-popconfirm>
                </div>
              </div>
              <div class="kt-text-caption text-warm-500 font-mono [overflow-wrap:anywhere]">
                <span v-if="server.command">{{ server.command }} {{ argsText(server.args) }}</span>
                <span v-if="server.url">{{ server.url }}</span>
              </div>
              <p v-if="server.folder" class="kt-text-caption text-warm-500 mt-1 flex gap-1 min-w-0" data-test="mcp-folder">
                <span class="shrink-0">{{ t("foundServers.onlyIn") }}</span>
                <PathText :path="server.folder" />
              </p>
            </div>

            <div v-if="mcpServers.length === 0" class="text-warm-400 kt-text-body py-4 text-center">{{ t("settings.mcp.none") }}</div>

            <FoundServers :servers="mcpServers" @taken="loadMCP" />

            <div class="kt-v2-card p-4">
              <div class="kt-text-body font-medium text-warm-700 dark:text-warm-300 mb-3">{{ t("settings.mcp.addServer") }}</div>
              <div class="grid grid-cols-2 tight:grid-cols-1 gap-3">
                <div>
                  <label class="kt-text-body text-warm-500 mb-1 block">{{ t("settings.mcp.name") }}</label>
                  <el-input :aria-label="t('settings.mcp.name')" v-model="mcpForm.name" data-control="mcp.name" size="small" placeholder="my-server" />
                  <p v-if="mcpNameTaken" class="kt-text-caption text-amber-shadow dark:text-amber-light mt-1" role="status" data-test="mcp-name-taken">{{ t("settings.mcp.nameTaken") }}</p>
                </div>
                <div>
                  <label class="kt-text-body text-warm-500 mb-1 block">{{ t("settings.mcp.transport") }}</label>
                  <el-select :aria-label="t('settings.mcp.transport')" v-model="mcpForm.transport" data-control="mcp.transport" size="small" class="w-full">
                    <el-option v-for="option in MCP_TRANSPORT_OPTIONS" :key="option.value" :value="option.value" :label="t(option.labelKey)" />
                  </el-select>
                  <p class="kt-text-caption text-warm-500 mt-1" data-test="mcp-add-transport-hint">{{ t(transportOption(mcpForm.transport).hintKey) }}</p>
                </div>
                <div v-if="mcpForm.transport === 'stdio'">
                  <label class="kt-text-body text-warm-500 mb-1 block">{{ t("settings.mcp.command") }}</label>
                  <el-input :aria-label="t('settings.mcp.command')" v-model="mcpForm.command" data-control="mcp.command" size="small" placeholder="npx" />
                </div>
                <div v-if="mcpForm.transport === 'stdio'">
                  <label class="kt-text-body text-warm-500 mb-1 block">{{ t("settings.mcp.args") }}</label>
                  <el-input :aria-label="t('settings.mcp.args')" v-model="mcpForm.argsStr" data-control="mcp.args" size="small" placeholder="-y @modelcontextprotocol/server-filesystem ./" />
                </div>
                <div v-if="mcpForm.transport !== 'stdio'" class="col-span-2 tight:col-span-1" data-test="mcp-add-url">
                  <label class="kt-text-body text-warm-500 mb-1 block">{{ t("settings.mcp.url") }}</label>
                  <el-input :aria-label="t('settings.mcp.url')" v-model="mcpForm.url" data-control="mcp.url" size="small" placeholder="https://mcp.example.com/mcp" />
                </div>
              </div>
              <div class="flex gap-2 mt-3">
                <el-button type="primary" size="small" :disabled="!mcpForm.name || (mcpForm.transport === 'stdio' ? !mcpForm.command : !mcpForm.url)" data-control="mcp.add" @click="addMCPServer">
                  {{ t(mcpNameTaken ? "settings.mcp.replace" : "settings.mcp.addServerButton") }}
                </el-button>
              </div>
            </div>
          </div>
        </SectionShell>

        <!-- ════════════════════════ Account ════════════════════════ -->
        <SectionShell v-if="section.id === 'account'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <div class="flex flex-col gap-4">
            <PeopleSwitch v-if="auth.mayChangeHost" />
            <AccountSection v-if="auth.currentUser" data-place="account" />
          </div>
        </SectionShell>

        <!-- ════════════════════════ Sites (lab cluster) ════════════════════════ -->
        <SectionShell v-if="section.id === 'sites'" :title="sectionTitle(section)" :hint="sectionHint(section)" bare>
          <SitesPane />
        </SectionShell>

        <!-- ════════════════════════ Agent runtime: sessions + drives ════════════════════════ -->
        <BehaviourSection v-if="section.id === 'runtime'" />

        <!-- ════════════════════════ Software: version, updates, install details ════════════════════════ -->
        <SoftwareSection v-if="section.id === 'software'" />

        <!-- ════════════════════════ Files: where they are, what may go ════════════════════════ -->
        <FilesSection v-if="section.id === 'storage'" />

        <AuditSection v-if="section.id === 'audit'" data-place="audit" :title="sectionTitle(section)" :hint="sectionHint(section)" />

        <!-- ════════════════════════ Appearance ════════════════════════ -->
        <AppearanceSection v-if="section.id === 'appearance'" />
        <NotificationsSection v-if="section.id === 'notifications'" />
        <DesktopAppSettings v-if="section.id === 'desktop'" />
        <StartupSection v-if="section.id === 'startup'" />
        <RemoteSection v-if="section.id === 'remote'" />
      </template>
    </SettingsLayout>
    <MCPServerEditModal v-model="mcpEditOpen" :server="mcpEditTarget" @saved="onMCPEditSaved" />
    <CodexLoginModal :open="codexModalOpen" :node="codexModalNode" @close="codexModalOpen = false" @done="onCodexLoginDone" />
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted, watch, onBeforeUnmount, watchEffect } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import AccountSection from "@/features/accounts/account/AccountSection.vue"
import PeopleSwitch from "@/features/accounts/people/PeopleSwitch.vue"
import AccountUsagePanel from "@/features/settings/account/AccountUsagePanel.vue"
import BehaviourSection from "@/features/settings/behaviour/BehaviourSection.vue"
import ModuleSettings from "@/features/settings/modules/ModuleSettings.vue"
import FilesSection from "@/features/settings/storage/FilesSection.vue"
import AuditSection from "@/features/settings/audit/AuditSection.vue"
import BackendForm from "@/features/settings/providers/BackendForm.vue"
import CodexLoginModal from "@/features/settings/providers/CodexLoginModal.vue"
import DesktopAppSettings from "@/features/settings/sections/DesktopAppSettings.vue"
import { onShownAgain } from "@/design/settings/useSectionLoad"
import OAuthProviderRow from "@/features/settings/providers/OAuthProviderRow.vue"
import OutageSettings from "@/features/settings/providers/OutageSettings.vue"
import { hasOutage } from "@/features/settings/providers/outage"
import PackageProviderRow from "@/features/settings/providers/PackageProviderRow.vue"
import ProviderLook from "@/features/settings/providers/ProviderLook.vue"
import { useProviderLooks } from "@/features/settings/providers/useProviderLooks"
import QwenEndpoint from "@/features/settings/providers/QwenEndpoint.vue"
import ProviderKeyRow from "@/features/settings/providers/ProviderKeyRow.vue"
import ConnectPart from "@/features/setup/settings/ConnectPart.vue"
import ConnectedGroup from "@/features/setup/settings/ConnectedGroup.vue"
import { connecting } from "@/features/setup/state"
import { deleteProvider } from "@/features/settings/providers/deletion/deleteProvider"
import MCPServerEditModal from "@/features/settings/modals/MCPServerEditModal.vue"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import AppearanceSection from "@/features/settings/sections/AppearanceSection.vue"
import ModelsSection from "@/features/settings/sections/ModelsSection.vue"
import NotificationsSection from "@/features/settings/sections/NotificationsSection.vue"
import FoundServers from "@/features/settings/sections/FoundServers.vue"
import PathText from "@/design/PathText.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import SettingsLayout from "@/features/settings/layout/SettingsLayout.vue"
import { step } from "@/features/pointing/pointing"
import NodeScope from "@/features/cluster/NodeScope.vue"
import SitesPane from "@/features/settings/sections/SitesPane.vue"
import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import RemoteSection from "@/features/settings/remote/RemoteSection.vue"
import StartupSection from "@/features/settings/startup/StartupSection.vue"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import SoftwareSection from "@/features/settings/software/SoftwareSection.vue"
import { useDensity } from "@/platform/device/useDensity"
import { LOOSE, score } from "@/features/shell/palette/find/match"
import { usePlaces } from "@/features/shell/palette/find/places"
import { useAuthStore } from "@/platform/hosts/auth"
import { activeSection, askedAnchor, leadTo, selectSection, whereIs } from "@/features/settings/store/settingsNav"
import { visibleSettingsGroups } from "@/features/settings/store/settingsSectionRegistry"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import "@/platform/i18n/settingsTexts"
import { invalidateProviderModels } from "@/platform/api/providerModels"

const auth = useAuthStore()
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { argsOf, argsText } from "@/features/settings/modules/commandArgs"
import { MCP_TRANSPORT_OPTIONS, transportOption } from "@/features/settings/modules/mcpTransports"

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

// A guide to a model points at what stands on that page.
watchEffect(() => activeTab.value === "providers" && step.value?.control.startsWith("setup.") && (connecting.value = true))

// ───────── Provider auth state ─────────

const providerKeys = ref([])
const editingKey = ref("")
const keyInput = ref("")

// Multi-node: which node's identity store are we managing? "_host" by
// default (today's behaviour). When the user picks a worker, every
// key + Codex-OAuth op routes to THAT worker's local config so OAuth
// tokens stay process-local and api_keys.yaml lives in the worker's
// own ``--home-dir`` instead of the host's.
const providerNode = ref("_host")

// Where the server keeps them; empty: keys are in the keychain of the system.
const KEYS_FILE = "api_keys.yaml"
const keysPlace = ref(KEYS_FILE)

function configureDiscovery(name) {
  providerNode.value = "_host"
  selectSection("providers")
  if (keyBackends.value.some((backend) => backend.name === name)) startEditKey(name)
}

async function loadKeys() {
  const node = providerNode.value
  const data = await settingsAPI.getKeys(node).catch(() => ({}))
  if (node !== providerNode.value) return
  providerKeys.value = data.providers || []
  keysPlace.value = data.stored_in ?? KEYS_FILE
}

function startEditKey(provider) {
  editingKey.value = provider
  keyInput.value = ""
}

// What the server keeps for a provider that asks for no key.
const NO_KEY = "not-needed"

const { looks, look } = useProviderLooks()
/** Say under the provider whether it can be used; its address may come back corrected. */
async function testBackend(name) {
  if (providerNode.value !== "_host") return
  const found = await look(name)
  const shown = backends.value.find((backend) => backend.name === name)
  if (found?.base_url && shown && found.base_url !== shown.base_url) await loadBackends()
}

async function saveKey(provider, key = keyInput.value) {
  if (!key) return
  try {
    await settingsAPI.saveKey(provider, key, providerNode.value)
    ElMessage.success(key === NO_KEY ? `${provider} · ${t("settings.providers.noKeyNeeded")}` : t("settings.keys.saved", { provider }))
    keyInput.value = ""
    // Close the editor only after both reloads so a newly keyed row never folds away in between.
    await loadKeys()
    await loadBackends()
    if (editingKey.value === provider) editingKey.value = ""
    testBackend(provider)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.keys.saveFailed"))
  }
}

async function deleteKey(provider) {
  try {
    await settingsAPI.removeKey(provider, providerNode.value)
    ElMessage.success(t("settings.keys.deleted", { provider }))
    await loadKeys()
    await loadBackends()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.keys.deleteFailed"))
  }
}

const codexModalOpen = ref(false)
const codexModalNode = ref("_host")

// A codex (Responses-API) backend uses ChatGPT OAuth login ONLY when it
// has no custom endpoint. With a base_url it authenticates via an API key,
// so we show the normal key-entry UI instead of the OAuth-only login.
function isOAuthCodex(backend) {
  return backend.backend_type === "codex" && !backend.base_url
}

function isGrokSubscription(backend) {
  return backend.backend_type === "grok-subscription"
}

function isOAuthBackend(backend) {
  return isOAuthCodex(backend) || isGrokSubscription(backend)
}

function runCodexLogin() {
  codexModalNode.value = providerNode.value || "_host"
  codexModalOpen.value = true
}

// How often a Codex login ended well here: the usage is asked for again.
const logins = ref(0)

async function onCodexLoginDone() {
  logins.value++
  invalidateProviderModels()
  ElMessage.success(t("settings.codex.done"))
  await loadKeys()
  await loadBackends()
}

// Backends and presets are the host's; keys and logins are each node's own.
watch(providerNode, () => {
  loadKeys()
})

// ───────── Backends / providers ─────────

const backends = ref([])
const justSaved = ref("")
const showBackendForm = ref(false)
const editingBackendName = ref("")
const backendForm = reactive({
  name: "",
  backend_type: "openai",
  base_url: "",
  provider_name: "",
  provider_native_tools: [],
  api_dialect: null,
  effective_api_dialect: null,
})
const nativeToolCatalog = ref([])

const backendsWithAuth = computed(() => {
  const keyMetaByProvider = new Map(providerKeys.value.map((provider) => [provider.provider, provider]))
  const backendNames = new Set(backends.value.map((backend) => backend.name))
  const configuredBackends = backends.value.map((backend) => {
    const keyMeta = keyMetaByProvider.get(backend.name) || {}
    return {
      ...backend,
      available: keyMeta.available ?? backend.available,
      env_var: keyMeta.env_var || backend.api_key_env || "",
      has_key: keyMeta.has_key ?? backend.has_token,
      masked_key: keyMeta.masked_key || "",
    }
  })
  const credentialOnlyProviders = providerKeys.value
    .filter((provider) => !backendNames.has(provider.provider))
    .map((provider) => ({
      name: provider.provider,
      backend_type: provider.backend_type || "credential",
      base_url: "",
      available: provider.available === true,
      built_in: provider.built_in === true,
      env_var: provider.env_var || "",
      has_key: provider.has_key === true,
      masked_key: provider.masked_key || "",
      credential_only: true,
    }))
  return [...configuredBackends, ...credentialOnlyProviders]
})

const oauthBackends = computed(() => backendsWithAuth.value.filter((b) => b.built_in && isOAuthBackend(b)))
const keyBackends = computed(() => backendsWithAuth.value.filter((b) => b.built_in && !isOAuthBackend(b)))
// Built-in key providers without a key fold away; the one being edited stays.
const showUnconfiguredKeys = ref(false)
const isFoldableKey = (backend) => !backend.has_key && backend.name !== editingKey.value
const foldableKeyCount = computed(() => keyBackends.value.filter(isFoldableKey).length)
const foldToggleLabel = computed(() => (showUnconfiguredKeys.value ? t("settings.providers.hideUnconfigured") : t("settings.providers.showUnconfigured", { n: foldableKeyCount.value })))
const shownKeyBackends = computed(() => (showUnconfiguredKeys.value ? keyBackends.value : keyBackends.value.filter((b) => !isFoldableKey(b))))
// Somebody who is led to a provider without a key finds it unfolded.
watch(
  [askedAnchor, keyBackends],
  ([anchor, backends]) => {
    if (!backends.some((b) => anchor === `provider:${b.name}`)) return
    if (backends.some((b) => anchor === `provider:${b.name}` && isFoldableKey(b))) showUnconfiguredKeys.value = true
    askedAnchor.value = ""
  },
  { immediate: true },
)
const packageBackends = computed(() => backendsWithAuth.value.filter((b) => b.source === "package"))
const customBackends = computed(() => backendsWithAuth.value.filter((b) => !b.built_in && !packageBackends.value.includes(b)))

/** Tell why a list stays empty; an account that may not read it is told by the page. */
function sayNotLoaded(err) {
  if (err?.response?.status !== 403) ElMessage.error(t("settings.listNotLoaded", { error: apiErrorDetail(err) }))
}

async function loadBackends() {
  try {
    const data = await settingsAPI.getBackends()
    backends.value = data.backends || []
  } catch (err) {
    sayNotLoaded(err)
  }
}

async function loadNativeTools() {
  try {
    const data = await settingsAPI.getNativeTools()
    nativeToolCatalog.value = data.tools || []
  } catch {
    nativeToolCatalog.value = []
  }
}

function resetBackendForm() {
  editingBackendName.value = ""
  backendForm.name = ""
  backendForm.backend_type = "openai"
  backendForm.base_url = ""
  backendForm.provider_name = ""
  backendForm.provider_native_tools = []
  backendForm.api_dialect = null
  backendForm.effective_api_dialect = null
}

function closeBackendForm() {
  resetBackendForm()
  showBackendForm.value = false
}

function toggleBackendForm() {
  if (showBackendForm.value) {
    closeBackendForm()
    return
  }
  resetBackendForm()
  showBackendForm.value = true
}

function startEditBackend(backend) {
  editingBackendName.value = backend.name
  backendForm.name = backend.name
  backendForm.backend_type = backend.backend_type || "openai"
  backendForm.base_url = backend.base_url || ""
  backendForm.provider_name = backend.provider_name || ""
  backendForm.provider_native_tools = Array.from(backend.provider_native_tools || [])
  backendForm.api_dialect = backend.api_dialect ?? null
  backendForm.effective_api_dialect = backend.effective_api_dialect ?? null
  showBackendForm.value = true
}

function onBackendFormUpdate({ key, value }) {
  if (key === "backend_type" && value !== backendForm.backend_type) {
    backendForm.api_dialect = null
    backendForm.effective_api_dialect = null
  }
  backendForm[key] = key === "provider_native_tools" ? Array.from(value || []) : value
}

async function saveBackend() {
  if (!backendForm.name || !backendForm.backend_type) return
  const backendName = backendForm.name.trim()
  const nativeTools = new Set(backendForm.provider_native_tools)
  if (backendForm.backend_type === "codex" && (backendForm.provider_name || backendName) === "codex") nativeTools.add("image_gen")
  const savedBackend = backends.value.find((backend) => backend.name === editingBackendName.value)
  try {
    await settingsAPI.saveBackend({
      name: backendName,
      backend_type: backendForm.backend_type,
      base_url: backendForm.base_url,
      provider_name: backendForm.provider_name || backendName,
      provider_native_tools: Array.from(nativeTools),
      ...(backendForm.backend_type === "openai" ? { api_dialect: backendForm.api_dialect } : savedBackend?.backend_type === "openai" ? { api_dialect: null } : {}),
    })
    ElMessage.success(t("settings.provider.saved", { name: backendName }))
    if (!editingBackendName.value) justSaved.value = backendName
    closeBackendForm()
    await loadBackends()
    await loadKeys()
    testBackend(backendName)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.provider.saveFailed"))
  }
}

let closed = false
let asking = false
// The question belongs to this page: it goes with it, also when the layout changes.
onBeforeUnmount(() => {
  closed = true
  if (asking) ElMessageBox.close()
})
async function deleteBackend(name) {
  asking = true
  const deleted = await deleteProvider(t, name, () => !closed)
  asking = false
  if (!deleted) return
  if (editingBackendName.value === name) closeBackendForm()
  await loadBackends()
  await loadKeys()
}

// ───────── MCP ─────────

const mcpServers = ref([])
const mcpForm = reactive({
  name: "",
  transport: "stdio",
  command: "",
  argsStr: "",
  url: "",
})

/** A server that has the name already is replaced when the form is saved. */
const mcpNameTaken = computed(() => mcpServers.value.some((server) => server.name === mcpForm.name))

const mcpEditOpen = ref(false)
const mcpEditTarget = ref(null)

function openMCPEdit(server) {
  mcpEditTarget.value = server
  mcpEditOpen.value = true
}

function onMCPEditSaved() {
  loadMCP()
}

async function loadMCP() {
  try {
    const data = await settingsAPI.listMCP()
    mcpServers.value = data.servers || []
  } catch (err) {
    sayNotLoaded(err)
  }
}

async function addMCPServer() {
  if (!mcpForm.name) return
  const said = mcpNameTaken.value ? "settings.mcp.saved" : "settings.mcp.added"
  try {
    const stdio = mcpForm.transport === "stdio"
    const payload = {
      name: mcpForm.name,
      transport: mcpForm.transport,
      command: stdio ? mcpForm.command : "",
      args: stdio ? argsOf(mcpForm.argsStr) : [],
      url: stdio ? "" : mcpForm.url,
    }
    await settingsAPI.addMCP(payload)
    ElMessage.success(t(said, { name: mcpForm.name }))
    mcpForm.name = ""
    mcpForm.command = ""
    mcpForm.argsStr = ""
    mcpForm.url = ""
    await loadMCP()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.mcp.addFailed"))
  }
}

async function removeMCPServer(name) {
  try {
    await settingsAPI.removeMCP(name)
    ElMessage.success(t("settings.mcp.removed", { name }))
    await loadMCP()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.mcp.removeFailed"))
  }
}

// ───────── Lifecycle ─────────

onMounted(async () => {
  await loadKeys()
  await loadBackends()
  await loadNativeTools()
  await loadMCP()
})
useServerChanged(["settings", "packages"], () => {
  loadBackends()
  loadMCP()
})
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
  margin-inline: -0.6rem;
  padding-inline: 0.6rem;
}
</style>

<style scoped>
.provider-section-title {
  font-size: var(--kt-fs-body);
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.provider-section-hint {
  font-size: var(--kt-fs-caption);
  line-height: 1.5;
  margin-top: 0.4rem;
  color: var(--el-text-color-secondary);
}
.provider-fold-toggle {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  margin-right: -7px;
  border-radius: 4px;
  color: var(--el-color-primary);
  cursor: pointer;
}
.provider-fold-toggle:hover,
.provider-fold-toggle:focus-visible {
  background: var(--el-fill-color-light);
}
.custom-provider-entry + .custom-provider-entry {
  border-top: 1px solid var(--el-border-color-lighter);
}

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

.attention-group {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 0.5rem;
  padding: 0.75rem;
}

.attention-group-children {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  border-top: 1px solid var(--el-border-color-lighter);
  padding: 0.75rem 0 0 0.75rem;
}

.attention-setting-row,
.attention-permission-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.attention-permission-row {
  border-top: 1px solid var(--el-border-color-lighter);
  padding-top: 0.75rem;
}

.attention-platform-badge {
  border-radius: 0.25rem;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-placeholder);
  font-size: var(--kt-fs-micro);
  line-height: 1rem;
  padding: 0 0.375rem;
}
</style>
