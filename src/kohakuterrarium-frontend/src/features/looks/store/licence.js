/** Under which licence KT's own pictures are; the repository's `LICENSE-figures.md` says it in full. */

export const BY = "© Kohaku-Lab"

const FIGURES = { name: "CC BY 4.0", link: "https://creativecommons.org/licenses/by/4.0/" }
// The own character of who draws them.
const KOHAKU = {
  name: "CC BY-NC-SA 4.0",
  link: "https://creativecommons.org/licenses/by-nc-sa/4.0/",
}

/** The licence of the pictures of one of KT's own looks, as `{name, link}`. */
export const licenceOf = (id) => (id === "kohaku" ? KOHAKU : FIGURES)
