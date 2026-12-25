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
    <p v-if="asksForChat" class="m-0" :class="HINT">{{ t("gems.tell.quietAlready", { from: draft.settings.quiet_from, to: draft.settings.quiet_to }) }}</p>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"

import { HINT, LABEL } from "@/features/gems/setup/words"
import AppStays from "@/features/gems/stay/AppStays.vue"
import WithComputer from "@/features/gems/stay/WithComputer.vue"
import { useStays } from "@/features/gems/stay/stays"
import DeviceNotices from "@/features/gems/tell/DeviceNotices.vue"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import { useI18n } from "@/platform/i18n/i18n"

/** Where a result reaches the user. The chat apps of a Gem that lives go into the slot. */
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
onMounted(() => props.asksForChat && serverStart.follow())
</script>
