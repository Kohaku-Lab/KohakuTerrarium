<template>
  <AppSheet :depth="ctx.sheetDepth.value" full :title="agent ? t('touch.model.of', { name: agent }) : t('touch.model.whose')" test-id="model-sheet" @close="ctx.closeSheet()" @back="ctx.backSheet()">
    <template v-if="!agent">
      <ModelRow v-for="name in agents" :key="name" :name="name" :detail="modelOfCreature(ctx.instance.value, ctx.chat, name)" :data-test="`model-agent-${name}`" @click="agent = name" />
    </template>
    <template v-else>
      <AskingRow v-if="asking.told.value" :key="agent" :name="agent" :told="asking.told.value" :busy="asking.busy.value" :error="asking.error.value" @choose="asking.choose" @left="ctx.closeSheet()" />
      <PhonePictures v-if="pictures.told.value" :key="`pictures-${agent}`" :pictures="pictures" />
      <KeyRow v-if="keys.told.value" class="kt-v2-line border-b px-4 py-2 min-h-14" :keys="keys" />
      <div class="kt-v2-float sticky top-0 z-1 px-4 pt-3 pb-2 flex items-center gap-1">
        <label class="kt-v2-edge kt-v2-panel flex-1 min-w-0 h-11 px-3 flex items-center gap-2 rounded-xl border focus-within:border-iolite">
          <span class="i-carbon-search shrink-0 text-warm-500" />
          <input v-model="query" type="search" class="flex-1 min-w-0 h-full border-0 bg-transparent text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none" :placeholder="t('touch.model.search')" :aria-label="t('touch.model.search')" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="search" data-test="model-search" />
        </label>
        <button type="button" class="w-11 h-11 shrink-0 flex items-center justify-center rounded-xl text-warm-500 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.model.refresh')" :disabled="inventory.refreshing.value" @click="inventory.refresh()"><span class="i-carbon-renew text-lg" :class="inventory.refreshing.value ? 'animate-spin' : ''" /></button>
      </div>
      <p class="m-0 px-4 pb-1 kt-text-caption text-warm-600 dark:text-warm-400" data-test="model-note">{{ t("touch.model.note") }}</p>
      <p v-if="error" class="m-0 px-4 pb-2 text-sm text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="model-error">{{ error }}</p>
      <div v-if="keyless" class="px-4 pb-3 flex items-center gap-3" role="alert" data-test="model-no-key">
        <p class="m-0 flex-1 min-w-0 kt-text-body text-warm-800 dark:text-warm-100 break-words">{{ t("touch.model.needsKey", { model: keyless.name, provider: nameOf(keyless) }) }}</p>
        <KButton v-if="auth.mayChangeHost" size="sm" variant="primary" class="shrink-0 min-h-11" data-test="model-connect" @click="openSettingsSection('providers', { anchor: `provider:${providerOf(keyless)}` })">{{ t("chat.noModel.open") }}</KButton>
      </div>

      <template v-if="searching">
        <ModelRow v-for="m in found" :key="keyOf(m)" :name="m.name" :detail="about(m, true)" :current="m === currentEntry" :busy="going === keyOf(m)" :disabled="!!going" :data-test="`model-${m.name}`" @click="use(m)" />
      </template>
      <template v-else>
        <CurrentModel v-if="current" :selector="current" :entry="currentEntry" :live="contextOfCreature(ctx.instance.value, ctx.chat, agent)" :busy="going === current" @change="switchTo($event, current)" />
        <ForNewRow v-if="currentEntry && forNew.may()" :key="agent" :current="current" :models="models" :for-new="forNew" :disabled="!!going" @saved="inventory.refresh()" />
        <template v-if="recents.length">
          <h3 :class="CAP">{{ t("touch.model.recent") }}</h3>
          <ModelRow v-for="r in recents" :key="r.selector" :name="r.name" :detail="r.detail" :busy="going === r.selector" :disabled="!!going" :data-test="`model-recent-${r.name}`" @click="switchTo(r.selector)" />
        </template>
        <h3 :class="CAP">{{ t("touch.model.all") }}</h3>
        <ChoiceRow :model-value="provider" :options="providers.map((p) => ({ id: p.name, label: providerName(p.name, true, p.title), count: p.count, dim: !p.available }))" class="px-4 pb-2" data-test="model-providers" test-id="model-provider" @update:model-value="picked = $event" />
        <OlderPackage v-if="behind" :provider="behind" class="m-0 px-4 pb-2" @leave="ctx.closeSheet()" />
        <ModelRow v-for="m in shown" :key="keyOf(m)" :name="m.name" :detail="about(m)" :current="m === currentEntry" :busy="going === keyOf(m)" :disabled="!!going" :data-test="`model-${m.name}`" @click="use(m)" />
        <button v-if="shown.length < presets.length" type="button" class="w-full min-h-11 px-4 flex items-center gap-2 text-left text-sm text-warm-700 dark:text-warm-200 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="model-more" @click="unfolded = provider"><span class="i-carbon-chevron-down text-warm-500" />{{ t("switcher.showMore", { count: presets.length - shown.length }) }}</button>
        <button v-if="auth.mayChangeHost" type="button" class="w-full min-h-11 px-4 flex items-center gap-2 text-left text-sm text-warm-700 dark:text-warm-200 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="model-add-provider" @click="connectModel()"><span class="i-carbon-add text-warm-500" aria-hidden="true" />{{ t("setup.connect") }}</button>
      </template>
      <p v-if="!(searching ? found : presets).length" class="m-0 px-4 py-6 text-center text-sm text-warm-500">{{ t(inventory.initialLoading.value ? "touch.session.loading" : "touch.model.none") }}</p>
    </template>
  </AppSheet>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { connectModel } from "@/state/setup/state"
import ChoiceRow from "@/design/choice/ChoiceRow.vue"
import AppSheet from "@/design/sheet/AppSheet.vue"
import KeyRow from "@/features/models/keys/KeyRow.vue"
import { useCreatureKeys } from "@/features/models/keys/useCreatureKeys"
import { usePictures } from "@/features/models/pictures/usePictures"
import AskingRow from "@/features/session/touch/pick/AskingRow.vue"
import PhonePictures from "@/features/session/touch/pick/PhonePictures.vue"
import { buildSelector, findEntry, parseSelector, presetsFor, providerList, providerOf } from "@/features/session/model/phone/modelPick"
import { contextOfCreature, modelOfCreature } from "@/features/session/model/phone/phoneModel"
import { useAsking } from "@/features/session/model/useAsking"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureNames } from "@/features/session/settings/settingsModel"
import { switchCreatureModel } from "@/features/session/phone/switchCreatureModel"
import CurrentModel from "@/features/session/touch/pick/CurrentModel.vue"
import ForNewRow from "@/features/session/touch/pick/ForNewRow.vue"
import ModelRow from "@/features/session/touch/pick/ModelRow.vue"
import { eachModelOnce, recentModels } from "@/features/session/touch/pick/recentModels"
import { useForNewCreatures } from "@/features/models/choice/forNewCreatures"
import { fold } from "@/features/models/inventory/modelOrder"
import { optionLine, optionWords } from "@/features/models/named/optionWords"
import OlderPackage from "@/features/models/inventory/OlderPackage.vue"
import { olderPackageOf } from "@/features/models/inventory/olderPackage"
import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { providerName } from "@/features/models/inventory/providerName"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { accessOf, selectableRows } from "@/features/models/inventory/modelAccess"

/**
 * Whether one creature asks before changes, and its model, on a phone: the one in use with
 * its variations, those used lately, then all by provider. A tap switches. Without
 * `initialAgent` (in a channel) it asks first whose model it is.
 */
const props = defineProps({ initialAgent: { type: String, default: "" } })

const CAP = "m-0 min-h-10 flex items-end px-4 pb-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400"
const RECENT_SHOWN = 4

const { t } = useI18n()
const ctx = useSessionV2()
const inventory = useModelInventory()
const auth = useAuthStore()

const agents = computed(() => creatureNames(ctx.instance.value))
const agent = ref(agents.value.includes(props.initialAgent) ? props.initialAgent : agents.value.length === 1 ? agents.value[0] : "")
const asking = useAsking(ctx, () => agent.value)
const pictures = usePictures(
  () => ctx.sessionId.value,
  () => agent.value,
)
const current = computed(() => modelOfCreature(ctx.instance.value, ctx.chat, agent.value))
const keys = useCreatureKeys(
  () => ctx.sessionId.value,
  () => agent.value,
  () => current.value,
)
const query = ref("")
const picked = ref("")
const going = ref("")
const error = ref("")
// The model that was not switched to because its provider has no key.
const keyless = ref(null)
const forNew = useForNewCreatures(true)
const used = ref(recentModels())

// Only what the creature may run (backend flags of its class).
const models = computed(() => selectableRows(inventory.models.value || [], accessOf((ctx.instance.value?.creatures || []).find((c) => c.name === agent.value))))
const currentEntry = computed(() => findEntry(models.value, current.value))
const searching = computed(() => !!query.value.trim())
const providers = computed(() => providerList(models.value))
const provider = computed(() => [picked.value, currentEntry.value && providerOf(currentEntry.value), providers.value[0]?.name].find((name) => providers.value.some((p) => p.name === name)) || "")
const presets = computed(() => presetsFor(models.value, provider.value))
const backends = ref([])
const behind = computed(() => olderPackageOf(backends.value, provider.value))
// The provider whose models are all shown.
const unfolded = ref("")
const shown = computed(() => (unfolded.value === provider.value ? presets.value : fold(presets.value, (m) => m === currentEntry.value).front))
const found = computed(() => providerList(models.value, query.value).flatMap((p) => presetsFor(models.value, p.name, query.value)))

// The other creatures' models are offered too, so the first visit has some.
const recents = computed(() =>
  eachModelOnce([current.value, ...used.value, ...agents.value.map((name) => modelOfCreature(ctx.instance.value, ctx.chat, name))])
    .map((selector) => ({ selector, entry: findEntry(models.value, selector) }))
    .filter(({ entry }) => entry && entry !== currentEntry.value)
    .slice(0, RECENT_SHOWN)
    .map(({ selector, entry }) => ({ selector, name: entry.name, detail: [nameOf(entry), optionLine(optionWords(parseSelector(selector).selections, entry, t))].filter(Boolean).join(" · ") })),
)

const nameOf = (m) => providerName(providerOf(m), true, m.provider_title)
const keyOf = (m) => buildSelector(providerOf(m), m.name)
function about(m, withProvider = false) {
  return [withProvider && nameOf(m), m.model !== m.name && m.model, m.is_default && t("touch.model.default"), !m.available && t(m.provider_missing ? "switcher.providerMissing" : "touch.model.noKey")].filter(Boolean).join(" · ")
}

function use(m) {
  if (m !== currentEntry.value) switchTo(keyOf(m))
}

/** Switch to `selector`; the sheet closes, except when only the variation of model `within` changes. */
async function switchTo(selector, within = "") {
  if (going.value) return
  const name = agent.value
  going.value = within || selector
  error.value = ""
  keyless.value = null
  try {
    const canonical = await switchCreatureModel(ctx, name, selector)
    if (within) return
    ElMessage.success(t("touch.model.switched", { name, model: parseSelector(canonical).name }))
    ctx.closeSheet()
  } catch (err) {
    const entry = findEntry(models.value, selector)
    if (entry && !entry.available && !entry.provider_missing) keyless.value = entry
    else error.value = t("touch.model.failed", { error: err?.response?.data?.detail || err?.message || String(err) })
  } finally {
    going.value = ""
  }
}

onMounted(async () => {
  // Without it the sheet lacks only the line about an older package.
  inventory.catalog
    ?.getBackends()
    .then((found) => (backends.value = found.backends || []))
    .catch(() => {})
  await inventory.ensureLoaded()
  await inventory.revalidateIfStale?.()
})
</script>
