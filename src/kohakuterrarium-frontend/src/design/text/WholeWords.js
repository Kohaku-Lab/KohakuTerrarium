import { h } from "vue"

const WORDS = /([!-~]+)/
// A dash inside a word, as in `--maxfail=1` or `@kt-biome`, where a line would end.
const DASHED = /-[!-~]/

/**
 * Text of a command or a file that breaks between its words: a line never ends
 * after a dash inside one. A word longer than the line still breaks.
 */
export default function WholeWords({ text }) {
  return String(text)
    .split(WORDS)
    .map((part) =>
      DASHED.test(part)
        ? h("span", { class: "inline-block max-w-full align-top indent-0" }, part)
        : part,
    )
}
WholeWords.props = ["text"]
