import { dateLanguage } from "@/platform/time/dateText"

/** `names` as one phrase in the language the page is shown in, or in `shown`: "a, b and c". */
export const listText = (names, shown) =>
  new Intl.ListFormat(dateLanguage(shown), { type: "conjunction" })
    .formatToParts(names)
    .map(({ type, value }) =>
      type === "literal" && /^\p{L}+$/u.test(value) ? ` ${value} ` : value,
    )
    .join("")
