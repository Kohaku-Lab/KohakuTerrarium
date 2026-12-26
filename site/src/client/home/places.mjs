/** Where everybody of the story is: alone, with one creature more, and in line with a second jar. A wide stage reads as one row from left to right, a narrow one as a zigzag from the top left. */
const ROW = 0.462
const UNDER = 0.665

export const WIDE = {
  alone: { root: [0.0745, ROW], tasks: [0.287, ROW], swe: [0.5, ROW], feedback: [0.713, UNDER], reviewer: [0.9255, ROW] },
  grown: { root: [0.0745, ROW], tasks: [0.216, ROW], swe: [0.358, ROW], feedback: [0.5, UNDER], reviewer: [0.642, ROW], tester: [0.9255, ROW] },
  beside: { root: [0.0745, ROW], tasks: [0.1855, ROW], swe: [0.2965, ROW], feedback: [0.4075, UNDER], reviewer: [0.5185, ROW], docs: [0.6295, ROW], researcher: [0.7405, ROW], critic: [0.9255, ROW] },
  bends: { wire: 0.05, child: 0.1, answer: 0.1, next: 0 },
}

const ZIGZAG = { root: [0.2, 0.2], tasks: [0.6, 0.18], swe: [0.77, 0.335], feedback: [0.51, 0.555], reviewer: [0.22, 0.48], tester: [0.77, 0.67], docs: [0.42, 0.665], researcher: [0.77, 0.67], critic: [0.22, 0.81] }

/** Three alone take the whole height of a narrow stage. */
export const TALL = { alone: { root: [0.2, 0.2], tasks: [0.6, 0.19], swe: [0.77, 0.43], feedback: [0.55, 0.74], reviewer: [0.22, 0.69] }, grown: ZIGZAG, beside: ZIGZAG, bends: { wire: 0.06, child: -0.3, answer: 0.1, next: 0 } }
