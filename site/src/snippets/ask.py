from kohakuterrarium import Agent

clerk = await Agent.build("creatures/clerk")
await clerk.start()

result = await clerk.run("Which plants like shade?")
print(result.text)

await clerk.stop()
