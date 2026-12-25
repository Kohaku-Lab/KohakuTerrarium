<template>
  <div class="flex items-start gap-3" :data-group="entry.group">
    <div class="flex-1 min-w-0">
      <div class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ groupName(entry.group, t) }}</div>
      <div v-if="about" class="mt-0.5 kt-text-caption text-warm-500">{{ about }}</div>
    </div>
    <KButton v-if="place && auth.mayChangeHost" size="sm" variant="ghost" icon="i-carbon-settings" class="shrink-0" data-action="open-settings" :title="t('settings.modules.standing.open')" :aria-label="t('settings.modules.standing.open')" @click="openSettingsSection(place.section)">{{ narrow ? "" : t("settings.modules.standing.open") }}</KButton>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import { groupAbout, groupName, settingsPlace } from "@/features/settings/modules/moduleEntries"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** The head of an entry that is several plugins: its name, what it is for, and its settings. */
const props = defineProps({
  /** One of `moduleEntries()` that has a `group`. */
  entry: { type: Object, required: true },
  /** A list with little room: the button is its icon alone. */
  narrow: Boolean,
})

const { t } = useI18n()
const auth = useAuthStore()
const about = computed(() => groupAbout(props.entry.group, t))
const place = computed(() => settingsPlace(props.entry.modules.find((one) => one.settings_at)))
</script>
