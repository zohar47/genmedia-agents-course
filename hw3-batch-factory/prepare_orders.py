"""Turn the course's 200-row kids.csv into orders.csv with wish, greeting and prompt filled in."""

import csv
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "kids.csv"
TARGET = HERE / "orders.csv"

# country, scarf colors, landmark, local food
COUNTRIES = [
    ("Italy", "green, white and red", "the Colosseum in Rome", "a pizza"),
    ("China", "red and gold", "the Great Wall of China on green hills", "a basket of dumplings"),
    ("Egypt", "red, white and black", "the pyramids of Giza", "a bowl of dates"),
    ("Israel", "blue and white", "the old stone walls of Jerusalem", "a plate of hummus and pita"),
    ("Greece", "blue and white", "white houses with blue domes on Santorini", "a bowl of olives and feta"),
    ("USA", "red, white and blue", "the Statue of Liberty", "a burger with fries"),
    ("India", "saffron, white and green", "the Taj Mahal", "a thali platter with curries"),
    ("Thailand", "red, white and blue", "a golden Thai temple", "a plate of noodles"),
    ("Switzerland", "red and white", "the snowy Matterhorn and a wooden chalet", "a pot of cheese fondue"),
    ("South Africa", "green, gold and red", "Table Mountain above Cape Town", "a plate of grilled sausages"),
    ("France", "blue, white and red", "the Eiffel Tower in Paris", "a basket of croissants"),
    ("Japan", "red and white", "Mount Fuji with pink cherry blossoms", "a plate of sushi"),
    ("Brazil", "green and yellow", "the Sugarloaf Mountain in Rio", "a bowl of tropical fruit"),
    ("Mexico", "green, white and red", "the Chichen Itza pyramid", "a plate of tacos"),
    ("United Kingdom", "red, white and blue", "Big Ben and a red double-decker bus", "a pot of tea and scones"),
    ("Netherlands", "red, white and blue", "windmills beside a tulip field", "a stack of small pancakes"),
    ("Spain", "red and yellow", "the Sagrada Familia in Barcelona", "a pan of paella"),
    ("Australia", "blue, white and red", "the Sydney Opera House", "a plate of meat pies"),
    ("Kenya", "black, red and green", "a savanna with giraffes and acacia trees", "a bowl of roasted corn"),
    ("Peru", "red and white", "Machu Picchu in the mountains", "a bowl of corn and potatoes"),
    ("Canada", "red and white", "snowy pine forests and a frozen lake", "a stack of pancakes with maple syrup"),
    ("Turkey", "red and white", "hot air balloons over Cappadocia", "a plate of baklava"),
    ("Norway", "red, white and blue", "a fjord with colorful wooden houses", "a plate of waffles"),
    ("Morocco", "red and green", "a busy market square in Marrakech", "a pot of couscous"),
    ("Argentina", "light blue and white", "the Iguazu waterfalls", "a plate of empanadas"),
]

TEMPLATE = (
    "Children's storybook illustration. A happy {age}-year-old {who} playing with {gift}, "
    "wearing a scarf in {colors}, in front of {landmark}. Nearby: {food} on a small table. "
    "Warm vibrant colors, whimsical picture-book style. No text, no letters, no logos."
)


# Wishlist items that are hard to draw or read oddly as "playing with X".
RENAME = {
    "rC helicopter": "an RC helicopter",
    "lego set": "a Lego set",
    "camping gear": "camping gear",
    "design software": "a laptop with drawing software",
    "fabric": "colorful fabric for sewing",
    "filament": "a 3D printer",
    "sports equipment": "a sports bag with balls and rackets",
    "princess dress": "a princess dress",
    "tracks": "a toy train with tracks",
    "patterns": "sewing patterns and fabric",
    "crafts": "a craft kit",
}


# The first item of the wishlist is the gift drawn and judged, with an article when singular.
def first_gift(wishlist: str) -> str:
    gift = wishlist.split(",")[0].strip()
    gift = gift[0].lower() + gift[1:]
    if gift in RENAME:
        return RENAME[gift]
    if gift.startswith(("a ", "an ", "the ")) or gift.endswith("s"):
        return gift
    return f"an {gift}" if gift[0] in "aeiou" else f"a {gift}"


def fill(row: dict[str, str], index: int) -> dict[str, str]:
    country, colors, landmark, food = COUNTRIES[index % len(COUNTRIES)]
    gift = first_gift(row["wishlist"])
    return {
        **row,
        "gift": gift,
        "country": country,
        "wish": f"{row['name']} wishes for {gift}.",
        "greeting": f"Hi {row['name']}! A little gift from {country} is waiting for you.",
        "prompt": TEMPLATE.format(
            age=row["age"],
            who="child" if int(row["age"]) < 13 else "teenager",
            gift=gift,
            colors=colors,
            landmark=landmark,
            food=food,
        ),
    }


def main() -> None:
    with SOURCE.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    orders = [fill(row, i) for i, row in enumerate(rows)]
    with TARGET.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(orders[0]))
        writer.writeheader()
        writer.writerows(orders)
    print(f"{len(orders)} orders written to {TARGET.name}")


if __name__ == "__main__":
    main()
