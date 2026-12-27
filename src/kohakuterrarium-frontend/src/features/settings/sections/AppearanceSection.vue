<template>
  <SectionShell :title="t('settings.section.appearance')" :hint="`${t('settings.desc.appearance')} ${t('settings.thisDevice')}`" bare>
    <div class="flex flex-col gap-6" data-test="settings-appearance">
      <SettingsGroup data-place="look">
        <SettingsRow data-test="settings-theme" :title="t('common.theme')">
          <Segments :model-value="theme.choice" :options="themeOptions" :label="t('common.theme')" @update:model-value="theme.choose" />
        </SettingsRow>
        <SettingsRow :title="t('common.language')">
          <el-select :model-value="localeStore.locale" size="small" class="!w-40" @change="localeStore.setLocale">
            <el-option v-for="option in localeOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="pictures" :title="t('looks.title')">
        <SettingsRow data-test="settings-looks" :title="t('looks.shown')" :hint="t('looks.hint')" inline>
          <el-switch v-model="looksShown" />
        </SettingsRow>
        <SettingsRow v-if="looksShown" data-test="settings-looks-faces" :title="t('looks.faces')" :hint="t('looks.facesHint')" inline>
          <el-switch v-model="facesShown" />
        </SettingsRow>
        <SettingsRow v-if="looksShown" data-test="settings-looks-size" :title="t('looks.size')" :hint="t('looks.sizeHint')">
          <Segments v-model="chatSize" :options="sizeOptions" :label="t('looks.size')" />
        </SettingsRow>
        <SettingsRow v-if="looksShown" data-test="settings-looks-moves" :title="t('looks.moves')" :hint="t('looks.movesHint')">
          <Segments v-model="movement" :options="movementOptions" :label="t('looks.moves')" />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="display" :title="t('settings.appearance.display')">
        <SettingsRow :title="zoomTitle">
          <KButton size="sm" variant="ghost" icon="i-carbon-subtract" :aria-label="t('settings.appearance.zoomOut')" :disabled="zoom <= MIN_UI_ZOOM" @click="setZoom(zoom - ZOOM_STEP)" />
          <input type="range" :value="zoom" :min="MIN_UI_ZOOM" :max="MAX_UI_ZOOM" :step="ZOOM_STEP" class="w-28 accent-iolite" :aria-label="zoomTitle" @input="setZoom(parseFloat($event.target.value))" />
          <KButton size="sm" variant="ghost" icon="i-carbon-add" :aria-label="t('settings.appearance.zoomIn')" :disabled="zoom >= MAX_UI_ZOOM" @click="setZoom(zoom + ZOOM_STEP)" />
          <span class="w-10 text-right font-mono kt-text-caption text-warm-500">{{ Math.round(zoom * 100) }}%</span>
          <KButton v-if="isCompact" size="sm" variant="ghost" icon="i-carbon-reset" :aria-label="t('common.reset')" :disabled="zoom === defaultZoom" @click="setZoom(defaultZoom)" />
          <KButton v-else size="sm" variant="ghost" :disabled="zoom === defaultZoom" @click="setZoom(defaultZoom)">{{ t("common.reset") }}</KButton>
        </SettingsRow>
        <SettingsRow :title="t('settings.prefs.readingSize')">
          <Segments :model-value="theme.readingSize" :options="readingSizeOptions" :label="t('settings.prefs.readingSize')" @update:model-value="theme.setReadingSize" />
        </SettingsRow>
        <SettingsRow data-test="settings-layout" :title="t('density.layout')" :hint="t(oneOnly ? 'density.tabletLater' : 'density.layoutHint')">
          <Segments :model-value="layout" :options="layoutOptions" :label="t('density.layout')" @update:model-value="setOverride" />
        </SettingsRow>
        <SettingsRow v-if="isCompact" data-test="settings-room" :title="t('density.room')" :hint="t('density.roomHint')">
          <Segments v-model="facePlace" :options="faceOptions" :label="t('density.room')" />
        </SettingsRow>
        <SettingsRow data-test="settings-enter" :title="t('enter.title')" :hint="t('enter.hint', { key: MOD_KEY })">
          <Segments :model-value="enter" :options="enterOptions" :label="t('enter.title')" @update:model-value="setEnter" />
        </SettingsRow>
      </SettingsGroup>

      <section v-if="overlays.size" class="flex flex-col gap-0.5" data-place="overlays">
        <h3 class="m-0 kt-text-micro text-warm-500">{{ t("overlays.section.title") }}</h3>
        <OverlaysSettings />
      </section>

      <!-- Who may not see the audit page finds what they allowed here. -->
      <PageHosts v-if="!auth.mayChangeHost" />

      <SettingsFold :inside="[t('textSize.places')]" :places="['text-size']">
        <SettingsGroup data-place="text-size" :title="t('textSize.places')" :description="isCompact ? t('textSize.placesHint') : `${t('textSize.placesHint')} ${t('textSize.keys')}`">
          <SettingsRow v-for="(_, place) in TEXT_PLACES" :key="place" :title="t(`textSize.place.${place}`)" inline><TextSizeSteps :place="place" /></SettingsRow>
        </SettingsGroup>
      </SettingsFold>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import Segments from "@/design/choice/Segments.vue"
import TextSizeSteps from "@/design/textSize/TextSizeSteps.vue"
import { FACE_PLACES, facePlace } from "@/features/chat/room/phone/faces"
import { CHAT_SIZES, chatSize, facesShown, looksAnimated, looksShown } from "@/features/looks/store/shown"
import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import KButton from "@/design/ActionButton.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import PageHosts from "@/features/settings/audit/PageHosts.vue"
import { overlays } from "@/ext/overlay/overlays"
import OverlaysSettings from "@/ext/overlay/OverlaysSettings.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useDensity } from "@/platform/device/useDensity"
import { LOCALE_DISPLAY_NAMES, SUPPORTED_LOCALES, useLocaleStore } from "@/platform/i18n/locale"
import { DEFAULT_DESKTOP_ZOOM, DEFAULT_MOBILE_ZOOM, MAX_UI_ZOOM, MIN_UI_ZOOM, READING_SIZES, THEMES, useThemeStore } from "@/platform/prefs/theme"
import { useI18n } from "@/platform/i18n/i18n"
import { MOD_KEY } from "@/platform/keyboard/keyNames"
import { ENTER_CHOICES } from "@/platform/keyboard/send/rule"
import { useSendKey } from "@/platform/keyboard/send/useSendKey"
import { TEXT_PLACES } from "@/platform/textSize/places"

const ZOOM_STEP = 0.05

const theme = useThemeStore()
const auth = useAuthStore()
const localeStore = useLocaleStore()
const { t } = useI18n()
const { isCompact, columns, override, setOverride } = useDensity()
const { choice: enter, setChoice: setEnter } = useSendKey()

const localeOptions = SUPPORTED_LOCALES.map((value) => ({ value, label: LOCALE_DISPLAY_NAMES[value] || value }))
const THEME_WORDS = { light: "common.light", dark: "common.dark", system: "settings.desktop.material.auto" }
const themeOptions = computed(() => THEMES.map((value) => ({ id: value, label: t(THEME_WORDS[value]) })))
const LAYOUTS = ["auto", "compact", "tablet", "desktop"]
const layoutOptions = computed(() => LAYOUTS.map((value) => ({ id: value, label: t(`density.${value}`) })))
const layout = computed(() => (LAYOUTS.includes(override.value) ? override.value : "desktop"))
const faceOptions = computed(() => FACE_PLACES.map((value) => ({ id: value, label: t(`density.room.${value}`) })))
const enterOptions = computed(() => ENTER_CHOICES.map((value) => ({ id: value, label: t(`enter.${value}`) })))
// Two columns were chosen and have no room now.
const oneOnly = computed(() => override.value === "tablet" && columns.value === 1)
const sizeOptions = computed(() => CHAT_SIZES.map((value) => ({ id: value, label: t(`looks.size.${value}`) })))
const movementOptions = computed(() => ["on", "off"].map((value) => ({ id: value, label: t(`looks.moves.${value}`) })))
const movement = computed({
  get: () => (looksAnimated.value ? "on" : "off"),
  set: (value) => (looksAnimated.value = value === "on"),
})
const readingSizeOptions = computed(() => READING_SIZES.map((value) => ({ id: value, label: t(`settings.prefs.readingSize.${value}`) })))

// Zoom is kept per device class; the row shows the one this screen uses.
const zoom = computed(() => theme.uiZoom)
const zoomTitle = computed(() => t(theme.sizedForPhone ? "settings.prefs.mobileZoom" : "settings.prefs.desktopZoom"))
const defaultZoom = computed(() => (theme.sizedForPhone ? DEFAULT_MOBILE_ZOOM : DEFAULT_DESKTOP_ZOOM))

const setZoom = (value) => theme.setZoom(value)
</script>
