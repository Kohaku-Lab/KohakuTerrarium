/** Room for the numbers of a list that counts beyond 99. */

/** Teach a markdown-it instance to say how many digits, 3 or 4, the longest number of such a list has. */
export function applyLongNumberRule(md) {
  md.core.ruler.push("kt_long_numbers", (state) => {
    const open = []
    for (const token of state.tokens) {
      if (token.type === "ordered_list_open")
        open.push({ token, last: Number(token.attrGet("start") ?? 1) - 1 })
      else if (token.type === "bullet_list_open") open.push({})
      else if (token.type === "list_item_open") open.at(-1).last += 1
      else if (token.type === "bullet_list_close") open.pop()
      else if (token.type === "ordered_list_close") {
        const { token: list, last } = open.pop()
        if (last > 99) list.attrSet("data-digits", String(Math.min(String(last).length, 4)))
      }
    }
  })
}
