/**
 * Markdown that is still being written, as the HTML of each of its top-level blocks.
 *
 * Only the last block can still change when text is added, and a list before it, which goes
 * on when a "2" gets its dot. Those before are rendered once; the next call parses from there. Where a block begins and ends is what
 * the parser itself says. Link definitions (`[ref]: url`) reach every block, so a text that
 * has them is rendered whole each time.
 */

/** The tokens of each top-level block. */
function groups(tokens) {
  const all = []
  let one = []
  let depth = 0
  for (const token of tokens) {
    one.push(token)
    depth += token.nesting
    if (depth) continue
    all.push(one)
    one = []
  }
  return all
}

/** Where line `line` of `text` begins. */
function offsetOf(text, line) {
  let at = 0
  for (let left = line; left > 0; left--) at = text.indexOf("\n", at) + 1
  return at
}

const definesLinks = (env) => Object.keys(env.references || {}).length > 0

/** `md` is a markdown-it instance; `finish(html)` has the last word on the HTML of a block. */
export function createBlockRenderer(md, finish = (html) => html) {
  let settled = ""
  let kept = []

  function reset() {
    settled = ""
    kept = []
  }

  const draw = (tokens, env) => finish(md.renderer.render(tokens, md.options, env))

  function render(text) {
    if (!text.startsWith(settled)) reset()
    const rest = text.slice(settled.length)
    const env = {}
    const blocks = groups(md.parse(rest, env))
    if (definesLinks(env)) {
      if (!settled) return blocks.map((block) => draw(block, env))
      reset()
      const whole = {}
      return groups(md.parse(text, whole)).map((block) => draw(block, whole))
    }
    const drawn = blocks.map((block) => draw(block, env))
    const open = /_list_open$/.test(blocks.at(-2)?.[0].type) ? 2 : 1
    const line = blocks.at(-open)?.[0].map?.[0]
    if (!line) return [...kept, ...drawn]
    settled = text.slice(0, settled.length + offsetOf(rest, line))
    kept = [...kept, ...drawn.slice(0, -open)]
    return [...kept, ...drawn.slice(-open)]
  }

  return { render, reset }
}
