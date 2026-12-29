<template>
  <el-dropdown trigger="click" :persistent="false" placement="bottom-start" class="min-w-0" :disabled="!does" @command="(what) => $emit('run', what)">
    <button type="button" class="kt-tap-around min-w-0 max-w-full flex items-center gap-2.5 text-left rounded-lg outline-offset-4" :class="does ? 'cursor-pointer' : 'cursor-default'" :disabled="!does" :aria-label="t('gems.page.menu', { name: gem.name })" data-test="gem-menu">
      <GemFace :look="gem.look" :state="gem.state" :size="32" class="shrink-0" />
      <span class="min-w-0">
        <span class="flex items-center gap-1">
          <span class="truncate kt-text-emphasis leading-[1.25rem] font-semibold text-warm-800 dark:text-warm-100" data-test="gem-title">{{ gem.name }}</span>
          <span v-if="does" class="i-carbon-chevron-down shrink-0 kt-text-caption text-warm-500" />
        </span>
        <span class="block truncate kt-text-caption leading-[1.125rem]" :class="gem.state === 'working' ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-600 dark:text-warm-400'" :title="says" data-test="gem-state">{{ says }}</span>
      </span>
    </button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item command="diary" data-test="gem-diary-only"><span :class="diary ? 'i-carbon-checkmark' : 'i-carbon-notebook'" class="mr-2" />{{ t("gems.page.diary") }}</el-dropdown-item>
        <el-dropdown-item command="wake" :disabled="gem.state === 'working' || stopped" data-test="gem-wake"><span class="i-carbon-sunrise mr-2" />{{ t("gems.page.wake") }}</el-dropdown-item>
        <el-dropdown-item v-if="gem.state === 'resting'" command="endRest" :disabled="stopped" data-test="gem-end-rest"><span class="i-carbon-sun mr-2" />{{ t("gems.page.endRest") }}</el-dropdown-item>
        <el-dropdown-item v-else command="rest" :disabled="stopped" data-test="gem-rest"><span class="i-carbon-moon mr-2" />{{ t("gems.page.rest") }}</el-dropdown-item>
        <el-dropdown-item command="whole" :disabled="!session" data-test="gem-whole"><span class="i-carbon-launch mr-2" />{{ t("gems.page.whole") }}</el-dropdown-item>
        <li v-if="used" class="max-w-72 px-4 pt-2 pb-1 kt-text-caption leading-[1.125rem] text-warm-600 dark:text-warm-400" data-test="gem-used">{{ used }}</li>
        <el-dropdown-item command="another" divided data-test="gem-another"><span class="i-carbon-add mr-2" />{{ t("gems.page.another") }}</el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup>
import GemFace from "@/features/gems/face/GemFace.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** Who the page of a Gems is about and what it does now; pressed, what can be done with it. */
defineProps({
  gem: { type: Object, required: true },
  says: { type: String, default: "" },
  // Whether it lives here, so that something can be done with it.
  does: { type: Boolean, default: true },
  // Whether only its diary is shown.
  diary: { type: Boolean, default: false },
  stopped: { type: Boolean, default: false },
  // Its session while it is loaded.
  session: { type: String, default: "" },
  // What it used, in words.
  used: { type: String, default: "" },
})
// `run` with "diary", "wake", "rest", "endRest", "whole" or "another".
defineEmits(["run"])

const { t } = useI18n()
</script>
