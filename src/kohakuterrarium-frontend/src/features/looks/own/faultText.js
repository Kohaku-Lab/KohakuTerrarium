/** What is wrong with a file, in the language of the page; a fault of a newer server in its words. */
export function faultText(t, fault) {
  const key = `gems.look.fault.${fault.code}`
  const text = t(key, fault)
  return text === key ? fault.text : text
}
