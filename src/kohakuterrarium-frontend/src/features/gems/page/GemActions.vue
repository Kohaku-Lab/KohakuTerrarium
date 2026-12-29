<template>
  <div class="shrink-0 flex items-center gap-1" :class="touch ? '-mr-1' : ''">
    <template v-if="!touch">
      <button type="button" :class="[QUIET, only && view === 'chat' ? ON : '']" :aria-pressed="only" data-test="gem-only" @click="toggleOnly"><span class="i-carbon-filter shrink-0" />{{ t("gems.page.only") }}</button>
      <button type="button" :class="QUIET" :disabled="state === 'working' || stopped" data-test="gem-wake" @click="$emit('wake')"><span class="i-carbon-sunrise shrink-0" />{{ t("gems.page.wake") }}</button>
      <button type="button" :class="QUIET" :disabled="stopped" :data-test="resting.test" @click="$emit(resting.does)"><span :class="resting.icon" class="shrink-0" />{{ t(resting.text) }}</button>
    </template>
    <button v-if="list" type="button" :class="[ICON, view === 'list' ? ON : '']" :aria-pressed="view === 'list'" :title="t('gems.work.title')" :aria-label="t('gems.work.title')" data-test="gem-view-list" @click="show('list')"><span class="i-carbon-list-checked" /></button>
    <button v-if="!touch" type="button" :class="[ICON, view === 'memory' ? ON : '']" :aria-pressed="view === 'memory'" :disabled="!session" :title="t('gems.page.memory')" :aria-label="t('gems.page.memory')" data-test="gem-view-memory" @click="show('memory')"><span class="i-carbon-user-profile" /></button>
    <button type="button" :class="[ICON, view === 'settings' ? ON : '']" :aria-pressed="view === 'settings'" :title="t('gems.page.settings')" :aria-label="t('gems.page.settings')" data-control="gem.settings" data-test="gem-view-settings" @click="show('settings')"><span class="i-carbon-settings" /></button>
    <el-dropdown trigger="click" :persistent="false" placement="bottom-end" @command="run">
      <button type="button" :class="ICON" :title="t('gems.page.more')" :aria-label="t('gems.page.more')" data-test="gem-more"><span class="i-carbon-overflow-menu-vertical" /></button>
      <template #dropdown>
        <el-dropdown-menu>
          <template v-if="touch">
            <el-dropdown-item command="only" data-test="gem-only"><span :class="only ? 'i-carbon-checkmark' : 'i-carbon-filter'" class="mr-2" />{{ t("gems.page.only") }}</el-dropdown-item>
            <el-dropdown-item command="wake" :disabled="state === 'working' || stopped" data-test="gem-wake"><span class="i-carbon-sunrise mr-2" />{{ t("gems.page.wake") }}</el-dropdown-item>
            <el-dropdown-item :command="resting.does" :disabled="stopped" :data-test="resting.test"><span :class="resting.icon" class="mr-2" />{{ t(resting.text) }}</el-dropdown-item>
          </template>
          <el-dropdown-item v-if="touch" command="memory" :disabled="!session" data-test="gem-view-memory"><span class="i-carbon-user-profile mr-2" />{{ t("gems.page.memory") }}</el-dropdown-item>
          <el-dropdown-item command="whole" :disabled="!session" data-test="gem-whole"><span class="i-carbon-launch mr-2" />{{ t("gems.page.whole") }}</el-dropdown-item>
          <li v-if="used" class="max-w-72 px-4 pt-2 pb-1 kt-text-caption leading-[1.125rem] text-warm-600 dark:text-warm-400" data-test="gem-used">{{ used }}</li>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** What can be done with a Gems, at the top right of its page; on a `touch` screen most of it is in the menu. */
const props = defineProps({
  state: { type: String, required: true },
  stopped: { type: Boolean, default: false },
  // Its session while it is loaded.
  session: { type: String, default: "" },
  // What it used, in words.
  used: { type: String, default: "" },
  touch: { type: Boolean, default: false },
  // Whether its list has no place beside the conversation.
  list: { type: Boolean, default: false },
})
const emit = defineEmits(["wake", "rest", "endRest", "whole"])
const view = defineModel("view", { type: String, required: true })
const only = defineModel("only", { type: Boolean, required: true })

const QUIET = "h-9 px-2.5 rounded-lg flex items-center gap-1.5 kt-text-body whitespace-nowrap text-warm-600 dark:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 disabled:opacity-50"
const ICON = "w-9 h-9 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 rounded-lg flex items-center justify-center kt-text-title text-warm-600 dark:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50"
const ON = "!text-iolite dark:!text-iolite-light bg-iolite/10"

const { t } = useI18n()
const resting = computed(() => (props.state === "resting" ? { does: "endRest", icon: "i-carbon-sun", text: "gems.page.endRest", test: "gem-end-rest" } : { does: "rest", icon: "i-carbon-moon", text: "gems.page.rest", test: "gem-rest" }))

const show = (one) => (view.value = view.value === one ? "chat" : one)
function toggleOnly() {
  only.value = view.value !== "chat" || !only.value
  view.value = "chat"
}
function run(what) {
  if (what === "only") toggleOnly()
  else if (what === "memory") show("memory")
  else emit(what)
}
</script>
