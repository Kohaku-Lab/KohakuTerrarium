const kt = 'localhost:8001'

const started = await fetch(`http://${kt}/api/sessions/active/creature`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ config_path: 'creatures/clerk' }),
})
const { session_id } = await started.json()

const chat = new WebSocket(`ws://${kt}/ws/sessions/${session_id}/creatures/clerk/chat`)
chat.onopen = () => chat.send(JSON.stringify({ type: 'input', content: 'What likes shade?' }))
chat.onmessage = ({ data }) => {
  const frame = JSON.parse(data)
  if (frame.type === 'text') process.stdout.write(frame.content)
  if (frame.type === 'processing_end') chat.close()
}
