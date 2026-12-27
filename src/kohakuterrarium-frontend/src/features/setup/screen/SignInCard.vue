<template>
  <section class="kt-v2-card p-4 flex flex-col gap-3" data-test="setup-sign-in">
    <template v-if="signIn.code">
      <p :class="HINT">{{ t("setup.signIn.code") }}</p>
      <div class="flex items-center gap-2">
        <output class="flex-1 min-w-0 font-mono text-2xl tracking-widest select-all text-warm-800 dark:text-warm-100" data-test="setup-sign-in-code">{{ signIn.code }}</output>
        <button type="button" :class="SECONDARY" data-test="setup-copy-code" @click="copy(signIn.code)">{{ t(copied === signIn.code ? "setup.copied" : "setup.copy") }}</button>
      </div>
    </template>
    <p v-else :class="HINT">{{ t("setup.signIn.browser") }}</p>
    <div class="flex flex-wrap gap-2">
      <button type="button" :class="PRIMARY" data-control="setup.sign-in" data-test="setup-open-page" @click="openExternal(signIn.url)"><span class="i-carbon-launch" />{{ t("setup.signIn.open") }}</button>
      <button type="button" :class="SECONDARY" data-test="setup-copy-page" @click="copy(signIn.url)">{{ t(copied === signIn.url ? "setup.copied" : "setup.signIn.copy") }}</button>
    </div>
    <p v-if="signIn.code" :class="HINT" data-test="setup-code-warning">{{ t("setup.signIn.codeWarning") }}</p>
    <p v-if="copied === MANUAL" class="m-0 kt-text-caption leading-5 text-warm-500 break-all select-all">{{ signIn.url }}</p>
    <template v-if="signIn.field === 'address'">
      <button v-if="signIn.returns" type="button" :class="LINK" class="self-start -ml-1 text-left !whitespace-normal" :aria-expanded="stuck" data-test="setup-stuck" @click="stuck = !stuck">{{ t("setup.signIn.stuck") }}</button>
      <div v-if="stuck || signIn.paste" class="flex flex-col gap-2" data-test="setup-returned">
        <p :class="HINT">{{ signIn.paste_text.text }}</p>
        <ValueForm kind="returned" @send="$emit('code', $event)" />
      </div>
    </template>
    <ValueForm v-else-if="signIn.paste" kind="code" @send="$emit('code', $event)" />
    <button v-if="!signIn.code && !signIn.paste" type="button" :class="LINK" class="self-start -ml-1 text-left !whitespace-normal" data-test="setup-by-code" @click="$emit('by-code')">{{ t("setup.signIn.byCode") }}</button>
  </section>
</template>

<script setup>
import { ref } from "vue"

import { HINT, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import ValueForm from "@/features/setup/screen/ValueForm.vue"
import { copyText } from "@/platform/clipboard/clipboard"
import { openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The page of a sign-in, `{url, code?, paste?, field?, returns?}`: with a code to enter
 * there, with its code or the `address` at which it ended to bring back (`code`), or
 * coming back by itself unless the user wants a code instead (`by-code`).
 */
defineProps({ signIn: { type: Object, required: true } })
defineEmits(["code", "by-code"])

const MANUAL = Symbol("manual")
const { t } = useI18n()
const copied = ref("")
// Whether the page that comes back by itself did not get here.
const stuck = ref(false)

async function copy(text) {
  try {
    await copyText(text)
    copied.value = text
  } catch {
    // Without a clipboard the text is shown to select by hand.
    copied.value = MANUAL
  }
}
</script>
