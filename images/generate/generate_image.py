"""Draw one image with OpenAI and save it to a Supabase bucket."""

import base64
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

OPENAI_API_URL = 'https://api.openai.com/v1'
IMAGE_MODEL = 'gpt-image-2.6-sunburst'
REQUEST_TIMEOUT_SECONDS = 300

FRAME_RULES = """Draw one decorative ring that goes around a small round camera picture in a phone video.

- The canvas is square, and the ring is one perfect circle that reaches close to all four edges.
- The middle is one empty round opening, centered, 80 percent of the canvas wide.
- The opening and everything outside the ring, corners included, are fully transparent.
- Nothing crosses into the opening: no face, person, picture, text or fill.
- The ring is the same thickness all the way round, so the opening stays centered.
- Shapes are bold and still read when the ring is shown 1 inch wide.
- The art is original. Use no existing characters, logos or brand names."""

STICKER_RULES = """Draw one sticker that sits on top of a phone video.

- Show one simple picture, one number or one short phrase, and nothing else.
- Write words only if the subject gives them, spelled exactly as given.
- Add no small print, sources, captions or extra decoration.
- Shapes are bold and still read when the sticker is shown 1 inch wide.
- Center the sticker on a square canvas and keep all of it inside the edges.
- Everything around the sticker is fully transparent, with no scene behind it.
- The art is original. Use no existing characters, logos or brand names."""

PRESETS = {
    'frame': {
        'bucket': 'frames',
        'size': '1024x1024',
        'quality': 'high',
        'rules': FRAME_RULES,
    },
    'sticker': {
        'bucket': 'stickers',
        'size': '1024x1024',
        'quality': 'medium',
        'rules': STICKER_RULES,
    },
}


def main():
    preset_name = os.environ['IMAGE_PRESET']
    subject = os.environ['IMAGE_SUBJECT']
    style = os.environ['IMAGE_STYLE']
    preset = PRESETS[preset_name]
    bucket = preset['bucket']

    # An unset secret arrives as an empty string.
    if os.environ['OPENAI_API_KEY'] == '':
        sys.exit('The OPENAI_API_KEY secret is missing from this repo.')

    # Free checks of the bucket and key, before paying.
    send_to_storage('GET', f'/bucket/{bucket}')
    send_to_openai('GET', f'/models/{IMAGE_MODEL}')

    prompt = build_prompt(preset['rules'], subject, style)
    image_bytes = draw_image(prompt, preset['size'], preset['quality'])

    # The run number separates runs in the same second.
    run_number = os.environ['GITHUB_RUN_NUMBER']
    now = datetime.datetime.now(datetime.timezone.utc)
    drawn_at = now.strftime('%Y%m%d-%H%M%S')
    image_name = f'{preset_name}-{drawn_at}-{run_number}.png'
    send_to_storage('POST', f'/object/{bucket}/{image_name}', image_bytes)
    print(f'Saved {image_name} to the {bucket} bucket.')


def build_prompt(rules, subject, style):
    return f'{rules}\n\nSubject: {subject}\nStyle: {style}'


def draw_image(prompt, size, quality):
    image_request = {
        'model': IMAGE_MODEL,
        'prompt': prompt,
        'size': size,
        'quality': quality,
        'background': 'transparent',
        'output_format': 'png',
    }
    image_reply = send_to_openai('POST', '/images/generations', image_request)

    output_tokens = image_reply['usage']['output_tokens']
    print(f'Drew one image with {output_tokens} output tokens.')

    image_base64 = image_reply['data'][0]['b64_json']
    return base64.b64decode(image_base64)


def send_to_openai(method, path, body=None):
    # A pasted line break would print the key in an error.
    openai_key = os.environ['OPENAI_API_KEY'].strip()
    openai_headers = {
        'Authorization': 'Bearer ' + openai_key,
        'Content-Type': 'application/json',
    }

    body_bytes = None
    if body is not None:
        body_json = json.dumps(body)
        body_bytes = body_json.encode()

    openai_request = urllib.request.Request(
        OPENAI_API_URL + path,
        data=body_bytes,
        method=method,
        headers=openai_headers,
    )

    try:
        response = urllib.request.urlopen(openai_request, timeout=REQUEST_TIMEOUT_SECONDS)
    except urllib.error.HTTPError as http_error:
        stop_on_openai_error(http_error)

    response_bytes = response.read()
    response.close()
    return json.loads(response_bytes)


def stop_on_openai_error(http_error):
    if http_error.code == 401:
        sys.exit('OpenAI rejected the key in OPENAI_API_KEY.')

    # The full message can hold account details. Logs are public.
    error_reply = json.loads(http_error.read())
    error_type = error_reply['error']['type']
    error_code = error_reply['error']['code']
    sys.exit(f'OpenAI said no: status {http_error.code}, {error_type}, {error_code}.')


def send_to_storage(method, path, image_bytes=None):
    supabase_url = os.environ['SUPABASE_URL']
    secret_key = os.environ['SUPABASE_SECRET_KEY']
    storage_headers = {'apikey': secret_key, 'Content-Type': 'image/png'}

    storage_request = urllib.request.Request(
        supabase_url + '/storage/v1' + path,
        data=image_bytes,
        method=method,
        headers=storage_headers,
    )

    try:
        response = urllib.request.urlopen(storage_request, timeout=REQUEST_TIMEOUT_SECONDS)
    except urllib.error.HTTPError as http_error:
        error_text = http_error.read().decode()
        sys.exit(f'Supabase Storage said no to {path}: {error_text}')
    response.close()


if __name__ == '__main__':
    main()
