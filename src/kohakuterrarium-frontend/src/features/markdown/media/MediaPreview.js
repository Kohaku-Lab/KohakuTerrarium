// A picture of a message, taken through the media resolver (``mediaResolver.js``);
// a click shows it over the whole window. One that cannot be drawn says so and offers its file.
// Videos are drawn by ``VideoFilePreview.vue``.
import { defineComponent, h, ref, watch } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { downloadUrl } from "@/platform/links/download"
import { openImageLightbox } from "@/platform/links/imageLightbox"
import { wholePicture } from "@/platform/links/smallPicture"

import { useMediaResource } from "./mediaResolver.js"

function status(value, extraClass = "") {
  return h("span", { class: `kt-media-status ${extraClass}`.trim(), role: "status" }, value)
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
    const isUndrawn = ref(false)
    watch(media.url, () => (isUndrawn.value = false))

    /** Takes the whole picture where the small one does not come, else says that it is not shown. */
    async function onError() {
      const whole = wholePicture(media.url.value)
      if (whole !== media.url.value) {
        media.url.value = whole
        return
      }
      isUndrawn.value = true
      await media.failed()
    }

    function retry() {
      isUndrawn.value = false
      media.reload()
    }

    function undrawn() {
      const url = media.url.value
      const action = (label, onClick) =>
        h("button", { type: "button", class: "kt-media-status__do", onClick }, label)
      return h("span", { class: "kt-media-status is-error" }, [
        h("span", { role: "status" }, [
          props.name ? h("span", { class: "kt-media-status__name" }, props.name) : null,
          t("chat.media.pictureNotShown"),
        ]),
        h("span", { class: "kt-media-status__dos" }, [
          action(t("common.retry"), retry),
          action(t("chat.media.save"), () => downloadUrl(url, props.name || undefined)),
        ]),
      ])
    }

    return () => {
      const loading = props.labels?.loading || t("chat.media.loading")
      const unavailable = props.labels?.unavailable || t("chat.media.unavailable")
      if (media.state.value === "error") return status(media.error.value || unavailable, "is-error")
      if (!media.url.value) return media.state.value === "loading" ? status(loading) : null
      if (isUndrawn.value) return undrawn()
      const { url } = media
      const open = () => openImageLightbox(url.value)
      return h("img", {
        class: [props.imageClass, "cursor-zoom-in"],
        src: url.value,
        alt: props.alt,
        onError,
        role: "button",
        tabindex: 0,
        "aria-label": props.alt || props.name || undefined,
        onClick: open,
        onKeydown: (event) => {
          if (event.key !== "Enter" && event.key !== " ") return
          event.preventDefault()
          open()
        },
      })
    }
  },
})
