// A picture of a message, taken through the media resolver (``mediaResolver.js``).
// A click shows it large. Videos are drawn by ``VideoFilePreview.vue``.
import { defineComponent, h } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { openImageLightbox } from "@/platform/links/imageLightbox"

import { useMediaResource } from "./mediaResolver.js"

function status(value, extraClass = "") {
  return h("span", { class: `kt-media-status ${extraClass}`.trim(), role: "status" }, value)
}

// A picture on a link or a button is part of that.
function showLarge(event) {
  if (!event.target.closest("a, button")) openImageLightbox(event.target.src)
}

export const MediaImage = defineComponent({
  name: "SharedMediaImage",
  props: {
    src: { type: String, default: "" },
    alt: { type: String, default: "" },
    name: { type: String, default: "" },
    imageClass: { type: String, default: "kt-conversation-image" },
    // Optional per-instance overrides; the default resolves through the shared
    // ``chat.media.*`` dictionary so BOTH hosts show genuine localized status.
    labels: { type: Object, default: () => ({}) },
  },
  setup(props) {
    const { t } = useI18n()
    const media = useMediaResource(() => props.src, { kind: "image", name: () => props.name })
    return () => {
      const loading = props.labels?.loading || t("chat.media.loading")
      const unavailable = props.labels?.unavailable || t("chat.media.unavailable")
      if (media.state.value === "error") return status(media.error.value || unavailable, "is-error")
      if (!media.url.value) return media.state.value === "loading" ? status(loading) : null
      const { url, failed } = media
      return h("img", {
        class: props.imageClass,
        src: url.value,
        alt: props.alt,
        style: { cursor: "zoom-in" },
        onClick: showLarge,
        onError: failed,
      })
    }
  },
})
