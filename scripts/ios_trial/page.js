// Put into the page for the trial: does what the computer asks, and tells what came of it.
;(async () => {
  const at = "http://127.0.0.1:8200"
  const who = `${location.port}-${navigator.standalone ? "home" : "safari"}`
  for (;;) {
    try {
      const { n, js } = await (await fetch(`${at}/next?who=${who}`)).json()
      if (js) {
        let value
        try {
          value = await (0, eval)(js)
        } catch (error) {
          value = { error: String(error) }
        }
        await fetch(`${at}/done?n=${n}`, { method: "POST", body: JSON.stringify(value ?? null) })
      }
    } catch {}
    await new Promise((go) => setTimeout(go, 250))
  }
})()
