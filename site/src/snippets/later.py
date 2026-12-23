from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    clerk = await engine.add_creature("creatures/clerk", session="clerk.kohakutr")
    await clerk.run("The fern is reserved for Mei.")

# Tomorrow, after a restart:
async with await Terrarium.resume("clerk.kohakutr") as engine:
    clerk = engine.list_creatures()[0]
    result = await clerk.run("Who is the fern for?")
    print(result.text)
