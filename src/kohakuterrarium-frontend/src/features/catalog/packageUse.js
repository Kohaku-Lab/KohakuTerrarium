/** Who uses an installed package now. */

const isOf = (ref, names) => names.some((name) => String(ref || "").startsWith(`@${name}/`))

/** The names of the creatures of `pkg` in the running `graphs`, and of the other packages that need it. */
export function usersOf(pkg, packages, graphs) {
  const names = [pkg.name, pkg.manifest_name].filter(Boolean)
  const creatures = graphs.flatMap((graph) => graph.creatures || [])
  return {
    running: creatures.filter((one) => isOf(one.config_ref, names)).map((one) => one.name),
    needing: packages
      .filter((other) => other !== pkg && (other.needs || []).some((name) => names.includes(name)))
      .map((other) => other.name),
  }
}
