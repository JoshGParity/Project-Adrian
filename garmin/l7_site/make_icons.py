"""Draw the L7 page's home screen icons from its own pixel art.

Run by hand after the sprites or scenery change:
    python3 garmin/l7_site/make_icons.py
Needs Pillow. Writes the PNGs into garmin/l7_site/icons.
"""

import base64
import io
import math
import os

from PIL import Image

PAGE_PATH = 'garmin/l7_site/index.html'
ICON_FOLDER = 'garmin/l7_site/icons'
SKY_TOP_COLOR = '#88c8f8'
SKY_MIDDLE_COLOR = '#a8dcf8'
SKY_BOTTOM_COLOR = '#c8ecff'
SKY_TOP_SHARE = 0.34
SKY_MIDDLE_SHARE = 0.62
CLOUDS_TOP_SHARE = 0.08
GROUND_ROWS_SHOWN = 12
HILLS_BELOW_GROUND_TOP = 6
FEET_BELOW_GROUND_TOP = 5
STANDING_FRAME = 1
FRAMES_PER_SHEET = 4
GAP_BETWEEN_PLAYERS = 1
ICON_FILES = [
    {'name': 'apple-touch-icon.png', 'icon_size': 180, 'scale': 2},
    {'name': 'icon-192.png', 'icon_size': 192, 'scale': 2},
    {'name': 'icon-512.png', 'icon_size': 512, 'scale': 5},
]


def main():
    page = open(PAGE_PATH).read()

    clouds = read_page_image(page, '.wr-l-clouds')
    far_hills = read_page_image(page, '.wr-l-far')
    near_hills = read_page_image(page, '.wr-l-near')
    ground = read_page_image(page, '.wr-l-ground')
    syd_sheet = read_page_image(page, '.wr-sp.p2.walk')
    josh_sheet = read_page_image(page, '.wr-sp.p1.walk')
    syd = cut_standing_frame(syd_sheet)
    josh = cut_standing_frame(josh_sheet)

    os.makedirs(ICON_FOLDER, exist_ok=True)
    for icon_file in ICON_FILES:
        icon_size = icon_file['icon_size']
        scale = icon_file['scale']

        # Round up so the scaled art covers the icon.
        art_size = math.ceil(icon_size / scale)
        ground_top = art_size - GROUND_ROWS_SHOWN
        hills_bottom = ground_top + HILLS_BELOW_GROUND_TOP

        scene = draw_sky(art_size)
        add_strip(scene, clouds, round(art_size * CLOUDS_TOP_SHARE))
        add_strip(scene, far_hills, hills_bottom - far_hills.height)
        add_strip(scene, near_hills, hills_bottom - near_hills.height)
        add_strip(scene, ground, ground_top)
        add_players(scene, syd, josh, ground_top + FEET_BELOW_GROUND_TOP)

        # Nearest neighbour keeps the pixels square.
        scaled_size = art_size * scale
        scaled = scene.resize((scaled_size, scaled_size), Image.NEAREST)

        # Trim any extra edge evenly to the icon size.
        trim = (scaled_size - icon_size) // 2
        icon = scaled.crop((trim, trim, trim + icon_size, trim + icon_size))
        icon = icon.convert('RGB')
        icon.save(os.path.join(ICON_FOLDER, icon_file['name']))
        print(icon_file['name'], icon_size)


def read_page_image(page, selector):
    # The page's first rule for this selector holds the art.
    rule = page.split(selector + ' {')[1]
    encoded_image = rule.split('base64,')[1].split("'")[0]
    image_bytes = base64.b64decode(encoded_image)
    return Image.open(io.BytesIO(image_bytes)).convert('RGBA')


def cut_standing_frame(sheet):
    # Frame 1 of the walk is feet together.
    frame_width = sheet.width // FRAMES_PER_SHEET
    left = frame_width * STANDING_FRAME
    frame = sheet.crop((left, 0, left + frame_width, sheet.height))

    # Trim the see-through edges so the pair sits close.
    box = frame.getbbox()
    return frame.crop((box[0], 0, box[2], frame.height))


def draw_sky(art_size):
    # Same three bands as the page's hero.
    scene = Image.new('RGBA', (art_size, art_size), SKY_BOTTOM_COLOR)
    top_band = Image.new('RGBA', (art_size, round(art_size * SKY_TOP_SHARE)), SKY_TOP_COLOR)
    middle_band = Image.new('RGBA', (art_size, round(art_size * SKY_MIDDLE_SHARE)), SKY_MIDDLE_COLOR)
    scene.alpha_composite(middle_band, (0, 0))
    scene.alpha_composite(top_band, (0, 0))
    return scene


def add_strip(scene, strip, top):
    # Repeat the strip across the full width.
    left = 0
    while left < scene.width:
        scene.alpha_composite(strip, (left, top))
        left = left + strip.width


def add_players(scene, syd, josh, feet):
    # Center the pair, Syd on the left like the page.
    pair_width = syd.width + GAP_BETWEEN_PLAYERS + josh.width
    syd_left = (scene.width - pair_width) // 2
    josh_left = syd_left + syd.width + GAP_BETWEEN_PLAYERS

    scene.alpha_composite(syd, (syd_left, feet - syd.height))
    scene.alpha_composite(josh, (josh_left, feet - josh.height))


main()
