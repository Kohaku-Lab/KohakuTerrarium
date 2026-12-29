<template>
  <div class="flex flex-col gap-2" data-test="gem-screens">
    <span :class="LABEL">{{ t("gems.setup.screens") }}</span>
    <SettingsGroup>
      <SettingsRow :title="t('gems.setup.browser')" :hint="t('gems.setup.browserHint')" inline>
        <el-switch v-model="draft.settings.browser" :aria-label="t('gems.setup.browser')" data-test="gem-browser" />
      </SettingsRow>
    </SettingsGroup>
    <BrowserGroup v-if="mayChange && draft.settings.browser" of-one :node="HERE" />
    <SettingsGroup v-if="places.length">
      <SettingsRow :title="t('gems.setup.computer')" :hint="t('gems.setup.computerHint')" :status="shared" inline>
        <el-switch :model-value="!!chosen" :aria-label="t('gems.setup.computer')" data-test="gem-computer" @change="draft.settings.computer = $event ? best.id : ''" />
      </SettingsRow>
      <SettingsRow v-if="chosen && places.length > 1" :title="t('gems.setup.computerWhere')">
        <el-select v-model="draft.settings.computer" class="!w-72 max-w-full" :aria-label="t('gems.setup.computerWhere')" data-test="gem-computer-where">
          <el-option v-for="place in places" :key="place.id" :value="place.id" :label="t(`computer.place.${place.id}`)" />
        </el-select>
      </SettingsRow>
      <PlaceRow v-if="chosen" plain first :place="chosen" :busy="busy" @set-up="setUp(chosen)" @control="(name, value) => run(() => computerAPI.control(HERE, chosen.id, name, value))" />
    </SettingsGroup>
    <p v-if="error && mayChange" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
    <LicenceDialog v-if="asking" :licences="asking.licences" @accept="acceptLicences" @close="asking = null" />
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"

import { LABEL } from "@/design/settings/formText"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import BrowserGroup from "@/features/settings/computer/BrowserGroup.vue"
import LicenceDialog from "@/features/settings/computer/LicenceDialog.vue"
import PlaceRow from "@/features/settings/computer/PlaceRow.vue"
import { computerAPI } from "@/features/settings/computer/computerApi"
import { usePlaces } from "@/features/settings/computer/usePlaces"
import { useAuthStore } from "@/platform/hosts/auth"
import "@/platform/i18n/settingsTexts"
import { useI18n } from "@/platform/i18n/i18n"

/** The browser and the computer of one Gem, with what this machine still needs for them. */
const HERE = "_host"
/** What disturbs the user least, where it can be had. */
const RECOMMENDED = ["windows.background", "macos.background", "linux.direct"]
const draft = defineModel("draft", { type: Object, required: true })

const { t } = useI18n()
const mayChange = useAuthStore().mayChangeHost
const { settings, places: known, error, busy, take, run, asking, setUp, acceptLicences } = usePlaces(() => HERE)
const places = computed(() => known.value.filter((place) => place.status !== "not_here" || place.id === draft.value.settings.computer))
const best = computed(() => RECOMMENDED.map((id) => places.value.find((place) => place.id === id)).find(Boolean) || places.value.find((place) => place.status === "ready") || places.value[0])
const chosen = computed(() => places.value.find((place) => place.id === draft.value.settings.computer))
/** What every creature has, this one too. */
const shared = computed(() => {
  const all = settings.value?.places || []
  if (chosen.value || !all.length) return ""
  return t("gems.setup.computerShared", { places: all.map((id) => t(`computer.place.${id}`)).join(", ") })
})
onMounted(() => mayChange && take())
</script>
