from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium() as engine:
    writer = await engine.add_creature("creatures/clerk", name="writer")
    editor = await engine.add_creature("creatures/clerk", name="editor")
    await engine.connect(writer, editor, channel="drafts")

    async with editor.attach() as events:
        await writer.run("Write a label for the fern. Send it to #drafts.")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
