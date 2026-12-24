<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.tell.where") }}</span>
      <ul class="kt-v2-card m-0 p-0 list-none overflow-hidden">
        <li :class="ROW">
          <span class="i-carbon-notebook shrink-0 text-warm-500" /><span :class="NAME">{{ t("gems.tell.diary") }}</span
          ><span :class="HINT">{{ t("gems.tell.always") }}</span>
        </li>
        <li class="kt-v2-line border-t">
          <label :class="ROW" class="cursor-pointer"
            ><span class="i-carbon-notification shrink-0 text-warm-500" /><span :class="NAME">{{ t("gems.tell.app") }}</span
            ><el-switch v-model="draft.settings.app_notices" data-test="gem-app-notices"
          /></label>
          <DeviceNotices v-if="draft.settings.app_notices" class="pl-10.5 pr-3 pb-2.5 -mt-1" />
        </li>
        <li v-if="asksForChat" class="kt-v2-line border-t">
          <label :class="ROW" class="cursor-pointer"
            ><span class="i-carbon-chat shrink-0 text-warm-500" /><span :class="NAME">{{ t("gems.tell.chat") }}</span
            ><el-switch v-model="chat" data-test="gem-wants-chat"
          /></label>
          <p v-if="chat" class="m-0 pl-10.5 pr-3 pb-2.5 -mt-1" :class="HINT">{{ t("gems.tell.chatLater") }}</p>
        </li>
      </ul>
      <span v-if="!way" :class="HINT">{{ t("gems.tell.whereHint") }}</span>
    </div>
    <WithComputer v-if="asksForChat && serverStart.canOffer" v-model="withComputer" class="-mt-1.5" :hint="startHint" />
    <AppStays v-if="way" v-model="withComputer" :way="way" :offers="asksForChat" />
    <slot />
    <div v-if="stickersHere()?.stickers.length" class="flex flex-col gap-1.5">
      <label class="flex items-center gap-2 cursor-pointer"
        ><span :class="[LABEL, 'flex-1']">{{ t("stickers.gems") }}</span
        ><el-switch v-model="draft.settings.stickers" data-test="gem-stickers"
      /></label>
      <span :class="HINT">{{ t("stickers.gemsHint") }}</span>
    </div>
    <div class="flex flex-col gap-1.5">
      <label class="flex items-center gap-2 cursor-pointer"
        ><span :class="[LABEL, 'flex-1']">{{ t("gems.tell.quiet") }}</span
        ><el-switch :model-value="hasQuiet" data-test="gem-quiet" @change="setQuiet"
      /></label>
      <div v-if="hasQuiet" class="flex items-center gap-2 kt-text-body text-warm-600 dark:text-warm-400">
        <input v-for="key in ['quiet_from', 'quiet_to']" :key="key" type="time" class="kt-v2-card kt-v2-b h-9 px-2 border dark:[color-scheme:dark] font-mono kt-text-body text-warm-800 dark:text-warm-100" :class="key === 'quiet_to' ? 'order-2' : ''" :value="draft.settings[key]" :aria-label="t(`gems.tell.${key}`)" :data-test="`gem-${key}`" @change="setTime(key, $event.target.value)" />
        <span class="order-1">–</span>
      </div>
      <span :class="HINT">{{ t(hasQuiet ? "gems.tell.quietHint" : "gems.tell.noQuietHint") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"

import { NO_QUIET, QUIET } from "@/features/gems/model/draft"
import { HINT, LABEL } from "@/features/gems/setup/words"
import AppStays from "@/features/gems/stay/AppStays.vue"
import WithComputer from "@/features/gems/stay/WithComputer.vue"
import { useStays } from "@/features/gems/stay/stays"
import DeviceNotices from "@/features/gems/tell/DeviceNotices.vue"
import { loadStickers, stickersHere } from "@/features/stickers/store"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import { useI18n } from "@/platform/i18n/i18n"

/** Where a result reaches the user and when it may ring. The chat apps of a Gem that lives go into the slot. */
const props = defineProps({
  // The Gem does not live yet: ask what is only set up once.
  asksForChat: { type: Boolean, default: false },
})
const draft = defineModel("draft", { type: Object, required: true })
const chat = defineModel("chat", { type: Boolean, default: false })
const withComputer = defineModel("withComputer", { type: Boolean, default: false })

const ROW = "min-h-11 px-3 py-1.5 flex items-center gap-2.5"
const NAME = "flex-1 min-w-0 kt-text-body text-warm-800 dark:text-warm-100"

const { t } = useI18n()
const { way } = useStays()
const serverStart = useServerStartStore()
const startHint = computed(() => {
  const { computer } = serverStart.state
  return computer ? t("gems.stay.serverHintThere", { computer }) : t("gems.stay.serverHint")
})
onMounted(() => {
  loadStickers()
  if (props.asksForChat) serverStart.follow()
})
const hasQuiet = computed(() => draft.value.settings.quiet_from !== draft.value.settings.quiet_to)

function setQuiet(on) {
  Object.assign(draft.value.settings, on ? QUIET : { quiet_from: NO_QUIET, quiet_to: NO_QUIET })
}

function setTime(key, value) {
  if (value) draft.value.settings[key] = value
}
</script>
