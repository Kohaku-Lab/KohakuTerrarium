/** `- [ ] item` and `- [x] item` in chat text, drawn as a box that shows whether it is done. */

const BOX = /^\[([ xX])\]\s+/

/** Teach a markdown-it instance to draw the box of a list item. */
export function applyTaskListRule(md) {
  md.core.ruler.after("inline", "kt_task_list", (state) => {
    state.tokens.forEach((token, at) => {
      if (token.type !== "inline" || state.tokens[at - 2]?.type !== "list_item_open") return
      const first = token.children?.[0]
      const box = first?.type === "text" && BOX.exec(first.content)
      if (!box) return
      state.tokens[at - 2].attrJoin("class", "kt-task")
      const mark = new state.Token("kt_task_box", "", 0)
      mark.meta = { done: box[1] !== " " }
      first.content = first.content.slice(box[0].length)
      token.children.unshift(mark)
    })
  })
  md.renderer.rules.kt_task_box = (tokens, at) =>
    `<span class="kt-task__box" role="checkbox" aria-disabled="true" aria-checked="${tokens[at].meta.done}"></span>`
}
