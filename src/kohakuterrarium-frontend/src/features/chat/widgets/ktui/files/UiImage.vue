<template>
  <!-- A kt.ui picture: a data: URL or an image file, or why it is not shown. -->
  <slot v-if="url" :url="url"><img class="ktui-image" :src="url" :alt="alt" /></slot>
  <div v-else class="ktui-note ktui-file-note" :class="{ 'ktui-file-error': error }" :role="error ? 'alert' : 'status'" data-test="ktui-image-note">
    <template v-if="error"
      ><span class="i-carbon-image" /><span
        >{{ alt ? `${alt}: ${error}` : error }}<code v-if="shownPath" class="ktui-file-path">{{ shownPath }}</code></span
      ></template
    >
    <template v-else>{{ t("chat.file.loading") }}</template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useUiFile } from "./fileSource.js"
import { readablePath } from "@/features/files/uiFiles.js"
import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"

const props = defineProps({
  src: { type: null, default: "" },
  alt: { type: String, default: "" },
})

const t = useKtUiText()
const { value: url, error } = useUiFile(
  () => props.src,
  "image",
  () => t("chat.file.imageSource"),
)
const shownPath = computed(() => (typeof props.src === "string" && !props.src.startsWith("data:") ? readablePath(props.src).slice(0, 200) : ""))
</script>
