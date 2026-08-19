"""Download verified Wikimedia images locally and rewrite trip-itinerary.html."""
from __future__ import annotations

import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\Users\Forcepad\flight")
HTML_PATH = ROOT / "trip-itinerary.html"
IMG_DIR = ROOT / "images"

USER_AGENT = "FlightItineraryBot/1.0 (family trip itinerary; local use)"

# semantic local name -> (commons filename, preferred width)
ASSETS: dict[str, tuple[str, int]] = {
    "sydney-opera.jpg": ("Sydney Opera House Sails.jpg", 1920),
    "ana-cabin.jpg": (
        "BUSINESS CLASS CABIN 2 ALL NIPPON FLIGHT NH203 BOEING 787-800 DREAMLINER TOKYO HANEDA TO FRANKFURT AM MAIN JUNE 2012 (7456864810).jpg",
        1280,
    ),
    "ana-room.jpg": ("ANA Business Class - THE Room.jpg", 960),
    "ana-seat.jpg": ("JA814A class C seat.JPG", 960),
    "reef-turtle.jpg": ("Chelonia mydas is going for the air edit.jpg", 1920),
    "bondi.jpg": ("Sydney (AU), Bondi Beach -- 2019 -- 2349.jpg", 1280),
    "three-sisters.jpg": ("Blue mountains - three sisters.jpg", 960),
    "kiama.jpg": ("Little Blowhole Kiama New South Wales.jpg", 960),
    "coastal-walk.jpg": (
        "Sydney (AU), Bondi To Bronte Coastal Walk -- 2019 -- 2379.jpg",
        960,
    ),
    "hunter-valley.jpg": ("Lindeman's - Hunter Valley 2.jpg", 960),
    "koala.jpg": ("Koala (Phascolarctos cinereus).jpg", 960),
    "luna-park.jpg": ("2014-07-06 Luna Park Sydney 4.jpg", 960),
    "manly.jpg": ("Manly Beach.jpg", 960),
    "kuranda.jpg": ("Kuranda Scenic Railway.jpg", 960),
    "lake-tekapo.jpg": ("Lake Tekapo 02.jpg", 1920),
    "milford-sound.jpg": ("Mitre Peak, Milford Sound, New Zealand.jpg", 1280),
    "mt-cook.jpg": ("Aoraki (Mount Cook) from Hooker Glacier Lake.jpg", 960),
    "wanaka-tree.jpg": ('"The Tree" Lake Wanaka. NZ (24202789152).jpg', 960),
    "queenstown.jpg": ("Lake Wakatipu from Queenstown gondola.jpg", 960),
    "sydney-night.jpg": ("Sydney Harbour Bridge at night.jpg", 1280),
    # Singapore
    "jewel-rain-vortex.jpg": ("Rain Vortex, Jewel Changi Airport, 2024 (03).jpg", 1280),
    "gardens-by-the-bay.jpg": ("Supertree Grove, Gardens by the Bay, Singapore.jpg", 1280),
    "river-safari.jpg": ("Red Panda at River Safari, Singapore (27725425196).jpg", 960),
    "marina-bay-night.jpg": (
        "Marina Bay Sands, Singapore, at night - 20140215-01.jpg",
        1280,
    ),
    # Gold Coast / Sydney (semantic fixes)
    "movie-world.jpg": ("Movie World Entrance.jpg", 960),
    "sea-life.jpg": ("Sydney Aquarium Sea Life.jpg", 960),
    "surfers-paradise.jpg": (
        "Surfers Paradise, Gold Coast, Australia (Ank Kumar) 01.jpg",
        1280,
    ),
}

# old commons filename fragment -> local asset key
OLD_TO_LOCAL: dict[str, str] = {
    "Sydney_Opera_House_Sails.jpg": "sydney-opera.jpg",
    "BUSINESS_CLASS_CABIN_2_ALL_NIPPON_FLIGHT": "ana-cabin.jpg",
    "ANA_Business_Class_-_THE_Room.jpg": "ana-room.jpg",
    "JA814A_class_C_seat.JPG": "ana-seat.jpg",
    "Green_Sea_Turtle_grazing_on_the_Great_Barrier_Reef.jpg": "reef-turtle.jpg",
    "Bondi_Beach_01.jpg": "bondi.jpg",
    "Three_Sisters%2C_Blue_Mountains%2C_NSW%2C_Australia.jpg": "three-sisters.jpg",
    "Three_Sisters,_Blue_Mountains,_NSW,_Australia.jpg": "three-sisters.jpg",
    "Little_Blowhole_Kiama_New_South_Wales.jpg": "kiama.jpg",
    "Hunter_Valley_vineyards.jpg": "hunter-valley.jpg",
    "Koala_%28Phascolarctos_cinereus%29.jpg": "koala.jpg",
    "Luna_Park_Sydney_Entrance.jpg": "luna-park.jpg",
    "Manly_Beach%2C_New_South_Wales.jpg": "manly.jpg",
    "Kuranda_Skyrail_%28Cairns%29.jpg": "kuranda.jpg",
    "Lake_Tekapo_%28cropped%29.jpg": "lake-tekapo.jpg",
    "Mitre_Peak%2C_Milford_Sound%2C_New_Zealand.jpg": "milford-sound.jpg",
    "Aoraki_Mt_Cook_from_Hooker_Lake_track.jpg": "mt-cook.jpg",
    "Wanaka_Tree.jpg": "wanaka-tree.jpg",
    "Queenstown_and_Lake_Wakatipu.jpg": "queenstown.jpg",
    "Sydney_New_Year_Eve_2014_Fireworks_%286%29.jpg": "sydney-night.jpg",
}


def commons_download_url(filename: str, width: int) -> str:
    enc = urllib.parse.quote(filename.replace(" ", "_"), safe="")
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{enc}?width={width}"


def download_asset(local_name: str, filename: str, width: int) -> None:
    dest = IMG_DIR / local_name
    if dest.exists() and dest.stat().st_size > 10_000:
        print(f"skip {local_name} (exists)")
        return

    url = commons_download_url(filename, width)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            dest.write_bytes(data)
            print(f"saved {local_name} ({len(data)//1024} KB)")
            return
        except Exception as exc:
            wait = 5 * (attempt + 1)
            print(f"retry {local_name} ({exc}); sleep {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"failed to download {local_name}")


# full URL substring overrides (checked before fragment map)
URL_OVERRIDES: list[tuple[str, str]] = [
    (
        "Bondi_Beach_01.jpg/960px-Bondi_Beach_01.jpg",
        "images/coastal-walk.jpg",
    ),
]


def resolve_local(url: str) -> str | None:
    for fragment, local in URL_OVERRIDES:
        if fragment in url:
            return local
    for fragment, local in OLD_TO_LOCAL.items():
        if fragment in url:
            return f"images/{local}"
    return None


def main() -> None:
    IMG_DIR.mkdir(exist_ok=True)

    for local, (filename, width) in ASSETS.items():
        download_asset(local, filename, width)
        time.sleep(3.5)

    html = HTML_PATH.read_text(encoding="utf-8")

    # Replace img src and css background wikimedia URLs
    pattern = re.compile(
        r"https://upload\.wikimedia\.org/wikipedia/commons/thumb/[^\"')\s]+"
    )

    def repl(match: re.Match[str]) -> str:
        old = match.group(0)
        local = resolve_local(old)
        if local:
            return local
        return old

    html, n = pattern.subn(repl, html)

    # Fallback script
    html = html.replace(
        "this.src = 'https://upload.wikimedia.org/wikipedia/commons/thumb/7/72/Sydney_Opera_House_Sails.jpg/640px-Sydney_Opera_House_Sails.jpg';",
        "this.src = 'images/sydney-opera.jpg';",
    )

    HTML_PATH.write_text(encoding="utf-8", data=html)
    print(f"\nReplaced {n} wikimedia URLs with local images/")
    print("Done.")


if __name__ == "__main__":
    main()
