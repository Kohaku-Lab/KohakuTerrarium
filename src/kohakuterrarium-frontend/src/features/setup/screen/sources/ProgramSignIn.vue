<template>
  <AppSheet :title="t('kept.window.title', { program: name })" full body-class="flex flex-col" test-id="program-sign-in" @close="$emit('close')">
    <div class="shrink-0 px-4 py-3 flex flex-col gap-3">
      <p :class="HINT">{{ t("kept.window.about", { program: name }) }}</p>
      <div v-if="ended" class="flex flex-wrap items-center gap-3">
        <p :class="HINT" role="status" data-test="program-sign-in-over">{{ t("kept.window.over", { program: name }) }}</p>
        <button type="button" :class="PRIMARY" data-test="program-sign-in-again" @click="again">{{ t("kept.window.again") }}</button>
      </div>
      <div v-else class="flex flex-wrap gap-2">
        <button type="button" :class="PRIMARY" :disabled="!address" data-test="program-sign-in-open" @click="openExternal(address)"><span class="i-carbon-launch" />{{ t("setup.signIn.open") }}</button>
        <button type="button" :class="SECONDARY" :disabled="!address" data-test="program-sign-in-paste" @click="paste"><span class="i-carbon-paste" />{{ t("kept.window.paste") }}</button>
      </div>
      <p v-if="unread" :class="HINT" role="status">{{ t("kept.window.noPaste") }}</p>
    </div>
    <XtermHost :key="run" ref="terminal" class="flex-1" :path="`/ws/programs/${encodeURIComponent(program)}/sign-in`" @output="read" @ended="end" @state="follow" />
  </AppSheet>
</template>

<script setup>
import { onBeforeUnmount, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { HINT, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import XtermHost from "@/features/terminal/XtermHost.vue"
import { readClipboard } from "@/platform/clipboard/readClipboard"
import { openExternal } from "@/platform/links/openLinks"
import { keptAPI } from "@/state/connect/keptApi"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The login of a program on this phone, in the program's own terminal. The buttons above it
 * open the address the program shows and type what was copied there. `done` tells that the
 * program ended well, or that it had ended while this page was away.
 */
const props = defineProps({ program: { type: String, required: true }, name: { type: String, required: true } })
const emit = defineEmits(["close", "done"])

const AGAIN_MS = 1000
// Only a whole address: what follows it has come too.
const ADDRESS = /https:\/\/[^\s"'<>\u0000-\u001f\u007f]+(?=[\s"'<>\u0000-\u001f\u007f])/

const { t } = useI18n()
const terminal = ref(null)
const address = ref("")
const ended = ref(false)
const unread = ref(false)
const run = ref(0)
let written = ""
let timer = 0
let gone = false

function read(text) {
  if (address.value) return
  written += text
  address.value = written.match(ADDRESS)?.[0] || ""
}

function again() {
  written = address.value = ""
  ended.value = unread.value = false
  run.value++
}

function end(code) {
  ended.value = true
  if (code === 0) emit("done")
}

/** The phone may cut the line of a page it put to sleep; the program goes on meanwhile. */
function follow(state) {
  if (state === "closed" && !ended.value && !gone) timer = setTimeout(comeBack, AGAIN_MS)
}

async function comeBack() {
  try {
    const { signing_in: waits } = await keptAPI.look(props.program)
    if (gone) return
    if (waits) again()
    else emit("done")
  } catch {
    if (!gone) timer = setTimeout(comeBack, AGAIN_MS)
  }
}

async function paste() {
  unread.value = false
  try {
    const text = (await readClipboard()).trim()
    if (text) terminal.value?.enter(text)
  } catch {
    unread.value = true
  }
}

onBeforeUnmount(() => {
  gone = true
  clearTimeout(timer)
})
</script>
