/** The difference of two texts, line by line. */

const LCS_CELL_LIMIT = 4_000_000

/**
 * Line diff of `before` → `after` as [{kind: same|del|add, text}], aligned on
 * a longest common subsequence (common prefix and suffix trimmed first). A
 * middle larger than LCS_CELL_LIMIT cells is shown as removed then added.
 */
export function lineDiff(before, after) {
  const a = before.split("\n")
  const b = after.split("\n")
  let head = 0
  while (head < a.length && head < b.length && a[head] === b[head]) head++
  let tail = 0
  while (
    tail < a.length - head &&
    tail < b.length - head &&
    a[a.length - 1 - tail] === b[b.length - 1 - tail]
  )
    tail++
  const out = a.slice(0, head).map((text) => ({ kind: "same", text }))
  const x = a.slice(head, a.length - tail)
  const y = b.slice(head, b.length - tail)
  const n = x.length
  const m = y.length
  if (n * m > LCS_CELL_LIMIT) {
    for (const text of x) out.push({ kind: "del", text })
    for (const text of y) out.push({ kind: "add", text })
  } else {
    const width = m + 1
    const dp = new Int32Array((n + 1) * width)
    for (let i = n - 1; i >= 0; i--)
      for (let j = m - 1; j >= 0; j--)
        dp[i * width + j] =
          x[i] === y[j]
            ? dp[(i + 1) * width + j + 1] + 1
            : Math.max(dp[(i + 1) * width + j], dp[i * width + j + 1])
    let i = 0
    let j = 0
    while (i < n || j < m) {
      if (i < n && j < m && x[i] === y[j]) {
        out.push({ kind: "same", text: x[i++] })
        j++
      } else if (j >= m || (i < n && dp[(i + 1) * width + j] >= dp[i * width + j + 1]))
        out.push({ kind: "del", text: x[i++] })
      else out.push({ kind: "add", text: y[j++] })
    }
  }
  for (const text of a.slice(a.length - tail)) out.push({ kind: "same", text })
  return out
}
