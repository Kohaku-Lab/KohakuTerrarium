import { defineComponent, h } from "vue"

function plainText(content) {
  return h("div", { class: "kt-conversation-text" }, content || "")
}

/** One text part, read in its own render so a growing text redraws only this part. */
export default defineComponent({
  name: "ConversationTextPart",
  props: {
    part: { type: Object, required: true },
    renderText: { type: Function, default: null },
    breaks: { type: Boolean, default: false },
    assistant: { type: Boolean, default: false },
  },
  setup(props) {
    return () => {
      const text = props.part.content || props.part.text
      if (!props.renderText) return plainText(text)
      const options = props.assistant
        ? { assistant: true, streaming: props.part._streaming === true }
        : null
      return props.renderText(text, props.breaks, options)
    }
  },
})
