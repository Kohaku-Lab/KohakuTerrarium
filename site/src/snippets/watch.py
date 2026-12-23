from kohakuterrarium import Activity, Agent, TextChunk

clerk = await Agent.build("creatures/clerk")
await clerk.start()

async for event in clerk.run_stream("What do our notes say about ferns?"):
    match event:
        case TextChunk(text):
            print(text, end="")
        case Activity("tool_start", detail):
            print("tool:", detail)

await clerk.stop()
