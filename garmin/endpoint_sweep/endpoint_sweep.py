"""Call every official Personal API GET for one day and save the raw answers."""

import base64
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
# Words that would point at behavior logs in an answer.
SEARCH_WORDS = ['lifestyle', 'behavio', 'coffee', 'caffeine', 'journal', 'healthy', 'meal', 'habit', 'log']


def main():
    sweep_day = pick_sweep_day()
    print(f'Sweeping {sweep_day}.')

    access_token = get_access_token()

    # Find an activity id for the activity endpoints.
    activity_id = find_activity_id(sweep_day, access_token)

    endpoints = build_endpoints(sweep_day, activity_id)
    for i in range(len(endpoints)):
        endpoint = endpoints[i]
        payload = pull_endpoint(endpoint, access_token)
        print_search_hits(endpoint, payload)
        save_payload(endpoint, sweep_day, payload)


def pick_sweep_day():
    # A typed day wins. A bad day crashes here.
    typed_day = os.environ['SWEEP_DAY']
    if typed_day != '':
        typed_date = datetime.date.fromisoformat(typed_day)
        return typed_date.isoformat()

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


def find_activity_id(sweep_day, access_token):
    # The newest activity up to the sweep day.
    search_path = f'/activitylist-service/activities/search/activities?start=0&limit=1&endDate={sweep_day}'
    search_endpoint = {'name': 'Activity id lookup', 'path': search_path, 'is_file': False}
    payload = pull_endpoint(search_endpoint, access_token)

    activities = payload['body']
    if not isinstance(activities, list) or len(activities) == 0:
        return None
    return activities[0]['activityId']


def build_endpoints(sweep_day, activity_id):
    # Every GET in Garmin's Personal API Swagger, in its order.
    day = sweep_day
    paths = [
        ('Activity types', '/activity-service/activity/activityTypes/simple'),
        ('Activity search', f'/activitylist-service/activities/search/activities?start=0&limit=20&startDate={day}&endDate={day}'),
        ('Wellness activity summaries', f'/wellnessactivity-service/activity/summary/range/{day}/{day}'),
        ('Heart-rate zones', '/biometric-service/heartRateZones/v2'),
        ('Fitness age', f'/fitnessage-service/fitnessage/v2/{day}'),
        ('Weight goals', f'/goal-service/goal/user/effective/weightgoal/{day}/{day}'),
        ('HRV', f'/hrv-service/hrv/{day}'),
        ('HRV daily', f'/hrv-service/hrv/daily/{day}/{day}'),
        ('VO2 max', f'/metrics-service/metrics/maxmet/daily/{day}/{day}'),
        ('Food logs', f'/nutrition-service/food/logs/{day}'),
        ('Sleep', f'/sleep-service/sleep/dailySleep?date={day}'),
        ('Sleep summaries', f'/sleep-service/sleep/dailySleepSummariesByDate?startDate={day}&endDate={day}'),
        ('Hydration', f'/usersummary-service/stats/hydration/daily/{day}/{day}'),
        ('Steps', f'/usersummary-service/stats/steps/daily/{day}/{day}'),
        ('Stress', f'/usersummary-service/stats/stress/daily/{day}/{day}'),
        ('User summary', f'/usersummary-service/usersummary/daily?calendarDate={day}'),
        ('Daily summaries v2', f'/usersummary-service/v2/dailysummaries?startDate={day}&endDate={day}'),
        ('Weight all', f'/weight-service/weight/all/{day}/{day}'),
        ('Weight range', f'/weight-service/weight/range/{day}/{day}?includeAll=true'),
        ('Body Battery', f'/wellness-service/wellness/bodyBattery/reports/daily?startDate={day}&endDate={day}'),
        ('SpO2', f'/wellness-service/wellness/daily/spo2acclimation/{day}'),
        ('Heart rate', f'/wellness-service/wellness/dailyHeartRate?date={day}'),
        ('Menstrual summary', f'/periodichealth-service/menstrualcycle/summary/{day}'),
        ('Menstrual day view', f'/periodichealth-service/menstrualcycle/dayview/{day}?todayDate={day}'),
        ('Profile settings', '/userprofile-service/userprofile/settings'),
    ]

    endpoints = []
    for i in range(len(paths)):
        name = paths[i][0]
        path = paths[i][1]
        endpoints.append({'name': name, 'path': path, 'is_file': False})

    # The activity endpoints need an id. Without one they are skipped.
    if activity_id is None:
        print('No activity found, so the 3 activity-id endpoints are skipped.')
        return endpoints

    endpoints.append({'name': 'Activity detail', 'path': f'/activity-service/activity/{activity_id}', 'is_file': False})
    endpoints.append({'name': 'Activity workouts', 'path': f'/activity-service/activity/{activity_id}/workouts', 'is_file': False})
    endpoints.append({'name': 'Activity file', 'path': f'/download-service/files/activity/{activity_id}', 'is_file': True})
    return endpoints


def pull_endpoint(endpoint, access_token):
    endpoint_url = GARMIN_API_URL + endpoint['path']
    accept = 'application/json'
    if endpoint['is_file']:
        accept = 'application/zip, application/x-zip-compressed, application/octet-stream'
    endpoint_headers = {'Authorization': 'Bearer ' + access_token, 'Accept': accept}
    endpoint_request = urllib.request.Request(endpoint_url, headers=endpoint_headers)

    # A refused endpoint is saved with its status.
    try:
        response = urllib.request.urlopen(endpoint_request, timeout=REQUEST_TIMEOUT_SECONDS)
        status_code = response.status
        response_bytes = response.read()
        response.close()
    except urllib.error.HTTPError as http_error:
        status_code = http_error.code
        response_bytes = http_error.read()

    print(f'{endpoint["name"]}: status {status_code}, {len(response_bytes)} bytes.')

    # The activity file is a zip, kept as base64.
    if endpoint['is_file'] and status_code == 200:
        body = {'zip_base64': base64.b64encode(response_bytes).decode()}
        return {'status': status_code, 'path': endpoint['path'], 'body': body}

    response_text = response_bytes.decode(errors='replace')
    try:
        body = json.loads(response_text)
    except json.JSONDecodeError:
        body = response_text

    return {'status': status_code, 'path': endpoint['path'], 'body': body}


def print_search_hits(endpoint, payload):
    # Name each search word the answer holds.
    body_text = json.dumps(payload['body']).lower()
    hits = []
    for i in range(len(SEARCH_WORDS)):
        word = SEARCH_WORDS[i]
        if word in body_text:
            hits.append(word)

    if len(hits) > 0:
        print(f'  words found: {", ".join(hits)}')


def save_payload(endpoint, sweep_day, payload):
    supabase_url = os.environ['SUPABASE_URL']
    table_url = supabase_url + DISCOVERY_TABLE_PATH
    secret_key = os.environ['SUPABASE_SECRET_KEY']

    row = {'endpoint': 'Sweep ' + endpoint['name'] + ' ' + sweep_day, 'payload': payload}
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
