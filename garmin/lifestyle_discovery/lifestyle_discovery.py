"""Pull one day of Garmin lifestyle logs and save the raw answers."""

import datetime
import json
import os
import urllib.error
import urllib.request
import zoneinfo

LOCAL_TIME_ZONE = 'America/Chicago'
GARMIN_API_URL = 'https://personal.connectapi.garmin.com'
TOKEN_PATH = '/personalapitoken-service/personal-api/personal-api-key/token'
DISCOVERY_TABLE_PATH = '/rest/v1/discovery_garmin_raw_payloads'
REQUEST_TIMEOUT_SECONDS = 30


def main():
    discovery_day = pick_discovery_day()
    print(f'Pulling lifestyle logs for {discovery_day}.')

    access_token = get_access_token()

    # Pull each endpoint and save what Garmin answers.
    endpoints = build_endpoints(discovery_day)
    for i in range(len(endpoints)):
        endpoint = endpoints[i]
        payload = pull_endpoint(endpoint, access_token)
        save_payload(endpoint, discovery_day, payload)


def pick_discovery_day():
    # A typed day wins. A bad day crashes here.
    typed_day = os.environ['DISCOVERY_DAY']
    if typed_day != '':
        typed_date = datetime.date.fromisoformat(typed_day)
        return typed_date.isoformat()

    # Otherwise today, Chicago time.
    chicago_zone = zoneinfo.ZoneInfo(LOCAL_TIME_ZONE)
    now = datetime.datetime.now(chicago_zone)
    return now.date().isoformat()


def get_access_token():
    # Trade the Garmin key for a token. It is never printed.
    garmin_key = os.environ['GARMIN_CONNECT_KEY']
    token_url = GARMIN_API_URL + TOKEN_PATH
    token_headers = {'Authorization': 'ApiKey ' + garmin_key, 'Accept': '*/*'}
    token_request = urllib.request.Request(
        token_url,
        data=b'',
        method='POST',
        headers=token_headers,
    )

    response = urllib.request.urlopen(token_request, timeout=REQUEST_TIMEOUT_SECONDS)
    response_bytes = response.read()
    response.close()

    response_text = response_bytes.decode()
    return response_text.strip()


def build_endpoints(discovery_day):
    # Lifestyle paths come from python-garminconnect (api/base.py L368-375, commit 453af06).
    daily_log_path = f'/lifestylelogging-service/dailyLog/{discovery_day}'
    behaviours_path = f'/lifestylelogging-service/behaviours/{discovery_day}'
    stats_path = f'/lifestylelogging-service/behaviours/stats/{discovery_day}/{discovery_day}'

    # Food and hydration come from Garmin's own client (client.py L102, L124, commit 958ef58).
    food_logs_path = f'/nutrition-service/food/logs/{discovery_day}'
    hydration_path = f'/usersummary-service/stats/hydration/daily/{discovery_day}/{discovery_day}'

    endpoints = [
        {'name': 'Lifestyle daily log', 'path': daily_log_path},
        {'name': 'Lifestyle behaviours', 'path': behaviours_path},
        {'name': 'Lifestyle stats', 'path': stats_path},
        {'name': 'Food logs', 'path': food_logs_path},
        {'name': 'Hydration', 'path': hydration_path},
    ]
    return endpoints


def pull_endpoint(endpoint, access_token):
    endpoint_url = GARMIN_API_URL + endpoint['path']
    endpoint_headers = {'Authorization': 'Bearer ' + access_token, 'Accept': 'application/json'}
    endpoint_request = urllib.request.Request(endpoint_url, headers=endpoint_headers)

    # A refused endpoint is saved with its status, then the next one runs.
    try:
        response = urllib.request.urlopen(endpoint_request, timeout=REQUEST_TIMEOUT_SECONDS)
        status_code = response.status
        response_bytes = response.read()
        response.close()
    except urllib.error.HTTPError as http_error:
        status_code = http_error.code
        response_bytes = http_error.read()

    print(f'{endpoint["name"]}: status {status_code}, {len(response_bytes)} bytes.')

    # Keep the body as JSON when it is JSON, else as text.
    response_text = response_bytes.decode(errors='replace')
    try:
        body = json.loads(response_text)
    except json.JSONDecodeError:
        body = response_text

    payload = {'status': status_code, 'path': endpoint['path'], 'body': body}
    return payload


def save_payload(endpoint, discovery_day, payload):
    supabase_url = os.environ['SUPABASE_URL']
    table_url = supabase_url + DISCOVERY_TABLE_PATH
    secret_key = os.environ['SUPABASE_SECRET_KEY']

    row = {'endpoint': endpoint['name'] + ' ' + discovery_day, 'payload': payload}
    row_json = json.dumps([row])
    row_bytes = row_json.encode()

    write_headers = {'apikey': secret_key, 'Content-Type': 'application/json'}
    write_request = urllib.request.Request(
        table_url,
        data=row_bytes,
        method='POST',
        headers=write_headers,
    )

    # A failed write fails the run.
    response = urllib.request.urlopen(write_request, timeout=REQUEST_TIMEOUT_SECONDS)
    response.close()


if __name__ == '__main__':
    main()
