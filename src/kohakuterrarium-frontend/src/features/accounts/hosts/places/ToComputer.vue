<template>
  <section class="flex flex-col gap-4" data-test="to-computer">
    <div class="flex flex-col gap-1">
      <p :class="TEXT">{{ t("appPlace.code") }}</p>
      <button type="button" :class="[LINK, '-ml-1 self-start flex items-center gap-1']" :aria-expanded="installing" data-test="to-computer-none" @click="installing = !installing">{{ t("appPlace.none") }}<span :class="installing ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" /></button>
      <div v-if="installing" class="flex flex-col gap-3">
        <p v-for="line in INSTALL" :key="line.system" class="m-0 kt-text-caption text-warm-500">
          {{ line.system }}<code :class="CODE">{{ line.command }}</code>
        </p>
        <p class="m-0 kt-text-caption leading-5 text-warm-500">
          {{ t("appPlace.install") }} <code class="font-mono text-warm-700 dark:text-warm-200 select-all">{{ OPEN_COMMAND }}</code>
        </p>
        <button type="button" :class="[SECONDARY, 'self-start']" data-test="to-computer-send" @click="shareText(message)"><span class="i-carbon-share" aria-hidden="true" />{{ t("appPlace.send") }}</button>
      </div>
    </div>

    <div v-if="!typing" class="flex flex-col" data-control="place.scan">
      <QrCamera v-if="scanning" @found="scanned" @cancel="type" @failed="cameraFailed" />
      <button v-else type="button" :class="[PRIMARY, 'self-start']" :disabled="busy" data-test="to-computer-scan" @click="scan"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-qr-code'" aria-hidden="true" />{{ t("appPlace.scan.start") }}</button>
    </div>
    <p v-if="problem" :class="ERROR" role="alert" data-test="to-computer-problem">{{ problem }}</p>
    <button v-if="other" type="button" :class="[LINK, '-ml-1 self-start']" data-test="to-computer-anyway" @click="open(other)">{{ t("appPlace.anyway") }}</button>

    <div class="flex flex-col gap-3" data-control="place.type">
      <form v-if="typing" class="flex flex-col gap-3" @submit.prevent="go(address, code)">
        <label>
          <span :class="LABEL">{{ t("appPlace.address") }}</span>
          <input v-model="address" type="text" inputmode="url" autocomplete="off" autocapitalize="none" spellcheck="false" :class="INPUT" placeholder="192.168.1.20:8031" data-test="to-computer-address" @input="reset" />
        </label>
        <label>
          <span :class="LABEL">{{ t("appPlace.beside") }}</span>
          <input v-model="code" type="text" autocomplete="off" autocapitalize="characters" autocorrect="off" spellcheck="false" :class="[INPUT, 'font-mono']" placeholder="ABCD-2345" data-test="to-computer-code" @input="reset" />
        </label>
        <button type="submit" :class="[PRIMARY, 'self-start']" :disabled="busy || !address.trim()" data-test="to-computer-go"><span v-if="busy" class="i-carbon-circle-dash animate-spin" aria-hidden="true" />{{ t("hosts.add.connect") }}</button>
      </form>
      <button v-if="!typing || canScan" type="button" :class="[LINK, '-ml-1 self-start']" data-test="to-computer-type" @click="typing ? scan() : type()">{{ t(typing ? "appPlace.scan.start" : "appPlace.type") }}</button>
    </div>
    <p class="m-0 kt-text-caption leading-5 text-warm-500">{{ t("appPlace.allow") }}</p>
  </section>
</template>

<script setup>
import { ref } from "vue"

import QrCamera from "@/features/accounts/hosts/add/QrCamera.vue"
import { canScan } from "@/features/accounts/hosts/add/scan"
import { ERROR, INPUT, LABEL, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { leadsOn } from "@/features/accounts/hosts/places/useAppPlace"
import { openComputer, shareText } from "@/platform/device/phoneApp"
import { findComputer, pageOf, readComputer } from "@/platform/hosts/computer"
import { useI18n } from "@/platform/i18n/i18n"
import { INSTALL, OPEN_COMMAND } from "@/platform/links/install"

/** In the app of a phone: the camera for the code of the computer, or its address by hand; the page of the computer opens in place of this one. */
const emit = defineEmits(["link"])

const TEXT = "m-0 kt-text-body leading-6 text-warm-700 dark:text-warm-200"
const CODE = "block mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200"

const { t } = useI18n()
const installing = ref(false)
const typing = ref(!canScan)
const scanning = ref(canScan)
const address = ref("")
const code = ref("")
const busy = ref(false)
const problem = ref("")
const other = ref("")
let attempt = 0

const message = [t("appPlace.sent"), ...INSTALL.map((line) => `${line.system}:\n${line.command}`), `${t("appPlace.sent.open")}\n${OPEN_COMMAND}`].join("\n\n")

function reset() {
  attempt += 1
  busy.value = leadsOn.value = false
  problem.value = other.value = ""
}

function scan() {
  reset()
  typing.value = false
  scanning.value = true
}

function type() {
  reset()
  scanning.value = false
  typing.value = true
}

function scanned(text) {
  scanning.value = false
  go(text)
}

function cameraFailed() {
  type()
  problem.value = t("hosts.problem.camera")
}

function open(url) {
  leadsOn.value = true
  openComputer({ url })
}

/** Open what was scanned or typed, once something answers there. */
async function go(text, typed = "") {
  reset()
  const wanted = readComputer(text, typed)
  if (!wanted) return (problem.value = t("hosts.problem.notAddress"))
  // A link for a page of another address keeps to its own steps.
  if (wanted.link) return emit("link", wanted.link)
  const mine = attempt
  busy.value = leadsOn.value = true
  const found = await findComputer(wanted.urls)
  if (mine !== attempt) return
  busy.value = false
  const page = found && pageOf(found.url, wanted.code)
  if (page && (found.what === "kt" || wanted.code)) return open(page)
  leadsOn.value = false
  if (!found) return (problem.value = t("appPlace.nothing"))
  problem.value = t("appPlace.other")
  other.value = page
}
</script>
