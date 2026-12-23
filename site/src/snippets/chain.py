from kohakuterrarium.compose import factory, pure

writer = factory("creatures/clerk")

def fits(label):
    if len(label) > 30:
        raise ValueError("too long for the pot")
    return label

ask = pure(lambda plant: f"Write a pot label for a {plant}, 30 letters at most.")
price = pure({"fern": "$4", "moss": "$2"}.get)

tag = (ask >> writer >> fits) * 3 & price
print(await tag("fern"))
