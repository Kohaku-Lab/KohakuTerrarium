/** The counts of a line, those that are zero left out: `[number, words]` each. */
export const counted = (...counts) =>
  counts
    .filter(([n]) => n)
    .map(([, words]) => words)
    .join(" · ")
