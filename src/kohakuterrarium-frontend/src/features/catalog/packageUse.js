/** Who uses an installed package now. */

const isOf = (ref, names) => names.some((name) => String(ref || "").startsWith(`@${name}/`))

/**
 * Who uses `pkg` of the machine `onNode`: the names of its creatures in the running `graphs`,
 * and of the other `packages` there that need it.
 */
export function usersOf(pkg, packages, graphs, onNode = "_host") {
  const names = [pkg.name, pkg.manifest_name].filter(Boolean)
  const creatures = graphs.flatMap((graph) =>
    (graph.creatures || []).filter((one) => (one.home_node || graph.node_id || "_host") === onNode),
  )
  return {
    running: creatures.filter((one) => isOf(one.config_ref, names)).map((one) => one.name),
    needing: packages
      .filter((other) => other !== pkg && (other.needs || []).some((name) => names.includes(name)))
      .map((other) => other.name),
  }
}
