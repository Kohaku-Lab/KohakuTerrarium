/** The letter and the colours for how a file differs from the last commit. */

const SAGE = "bg-sage/18 text-sage-ink"
const AMBER = "bg-amber/16 text-amber-shadow dark:text-amber-light"
const CORAL = "bg-coral/18 text-coral-shadow dark:text-coral-light"
const MARKS = {
  added: { letter: "A", tone: SAGE },
  modified: { letter: "M", tone: AMBER },
  renamed: { letter: "R", tone: AMBER },
  deleted: { letter: "D", tone: CORAL },
  conflicted: { letter: "!", tone: CORAL },
  written: {
    icon: "i-carbon-edit",
    tone: "bg-warm-200/70 dark:bg-warm-800 text-warm-600 dark:text-warm-300",
  },
}

/** `{letter, icon, tone}` for a `status`. */
export const statusMark = (status) => MARKS[status] || MARKS.modified
