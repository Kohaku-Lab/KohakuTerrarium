import { defineComponent, h } from "vue"

import { useSharedT } from "@/platform/i18n/sharedT"

const PREVIEW = 240

/** The begin of a thought, for one line. */
export function previewOf(text) {
  if (text.length <= PREVIEW) return text
  const last = text.charCodeAt(PREVIEW - 1)
  const cutsPair = last >= 0xd800 && last <= 0xdbff
  return `${text.slice(0, cutsPair ? PREVIEW - 1 : PREVIEW)}…`
}

const allOf = (part) => part.parts || [part]
const wholeOf = (part) =>
  allOf(part)
    .map(({ text, signature }) =>
      [text, signature && `[signature: ${signature}]`].filter(Boolean).join("\n"),
    )
    .join("\n\n")

/** What a model thought, one `part` or its `parts`, as one quiet line that opens; its text is read here, so a growing one redraws only this. */
export default defineComponent({
  name: "ReasoningPart",
  props: {
    part: { type: Object, required: true },
    open: { type: Boolean, default: false },
  },
  emits: ["toggle"],
  setup(props, { emit }) {
    const t = useSharedT()
    return () =>
      h(
        "details",
        {
          class: "kt-conversation-reasoning reasoning-details",
          open: props.open,
          onToggle: (event) => emit("toggle", event.currentTarget.open),
        },
        [
          h("summary", [
            h(
              "span",
              {
                class: "reasoning-summary-row inline-flex items-center gap-2 min-w-0 align-middle",
              },
              [
                h("span", t("chat.row.thinking")),
                h(
                  "span",
                  {
                    class:
                      "reasoning-preview truncate flex-1 min-w-0 text-warm-600 dark:text-warm-400 font-mono",
                  },
                  previewOf(allOf(props.part).at(-1).text || ""),
                ),
              ],
            ),
          ]),
          props.open ? h("pre", { class: "reasoning-full" }, wholeOf(props.part)) : null,
        ],
      )
  },
})
