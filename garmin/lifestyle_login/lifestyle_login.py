"""Log in to Garmin Connect and save one day of behavior logs raw."""

import datetime
import json
import os
import urllib.request
import zoneinfo

import garminconnect

LOCAL_TIME_ZONE = 'America/Chicago'
DISCOVERY_TABLE_PATH = '/rest/v1/discovery_garmin_raw_payloads'
WRITE_TIMEOUT_SECONDS = 20


def main():
    login_day = pick_login_day()
    print(f'Pulling behavior logs for {login_day}.')

    # Log in with the account's email and password. Neither is printed.
    garmin = garminconnect.Garmin(
        os.environ['GARMIN_EMAIL'],
        os.environ['GARMIN_PASSWORD'],
        return_on_mfa=True,
    )
    login_result = garmin.login()

    # Two-step verification stops a run with no one to type the code.
    login_status = login_result[0]
    if login_status == 'needs_mfa':
        print('Garmin asked for a two-step verification code.')
        save_payload('Behavior login', login_day, {'status': 'needs_mfa'})
        raise SystemExit(1)

    print('Logged in.')

    daily_log = call_garmin('Behavior daily log', garmin.get_lifestyle_logging_data, [login_day])
    save_payload('Behavior daily log', login_day, daily_log)

    behaviors = call_garmin('Behavior list', garmin.get_lifestyle_behaviors, [login_day])
    save_payload('Behavior list', login_day, behaviors)

    stats = call_garmin('Behavior stats', garmin.get_lifestyle_logging_stats, [login_day, login_day])
    save_payload('Behavior stats', login_day, stats)


def pick_login_day():
    # A typed day wins. A bad day crashes here.
    typed_day = os.environ['LOGIN_DAY']
    if typed_day != '':
        typed_date = datetime.date.fromisoformat(typed_day)
        return typed_date.isoformat()

    chicago_zone = zoneinfo.ZoneInfo(LOCAL_TIME_ZONE)
    now = datetime.datetime.now(chicago_zone)
    return now.date().isoformat()


def call_garmin(call_name, garmin_call, call_args):
    # A failed call is saved with its error, then the next one runs.
    try:
        body = garmin_call(*call_args)
    except Exception as call_error:
        error_name = type(call_error).__name__
        print(f'{call_name}: failed with {error_name}.')
        return {'status': 'error', 'error': error_name + ': ' + str(call_error)}

    body_text = json.dumps(body)
    print(f'{call_name}: ok, {len(body_text)} characters.')
    return {'status': 'ok', 'body': body}


def save_payload(call_name, login_day, payload):
    supabase_url = os.environ['SUPABASE_URL']
    table_url = supabase_url + DISCOVERY_TABLE_PATH
    secret_key = os.environ['SUPABASE_SECRET_KEY']

    row = {'endpoint': call_name + ' ' + login_day, 'payload': payload}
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
    response = urllib.request.urlopen(write_request, timeout=WRITE_TIMEOUT_SECONDS)
    response.close()


if __name__ == '__main__':
    main()
