"""Save every raw answer about one day's activities, to find perceived effort."""

import datetime
import io
import os
import sys

import fitdecode

# The daily pull already holds the Garmin and Supabase calls.
sys.path.append('garmin/user_day')
import user_day_pull

DISCOVERY_TABLE_PATH = '/rest/v1/discovery_garmin_raw_payloads'


def main():
    # A bad day crashes here.
    test_day = os.environ['TEST_DAY']
    datetime.date.fromisoformat(test_day)

    users = user_day_pull.USERS
    for i in range(len(users)):
        user = users[i]
        test_user(user, test_day)


def test_user(user, test_day):
    garmin_key = os.environ[user['key_name']]
    access_token = user_day_pull.get_access_token(garmin_key)
    first_name = user['first_name']

    # The list shows whether it carries effort too.
    search_path = f'/activitylist-service/activities/search/activities?start=0&limit=100&startDate={test_day}&endDate={test_day}'
    activities = user_day_pull.get_garmin_data(search_path, access_token)
    save_payload(f'Effort test list {first_name} {test_day}', search_path, activities)
    print(f'{first_name}: {len(activities)} activities.')

    for i in range(len(activities)):
        activity_id = activities[i]['activityId']

        detail_path = f'/activity-service/activity/{activity_id}'
        detail = user_day_pull.get_garmin_data(detail_path, access_token)
        save_payload(f'Effort test detail {first_name} {activity_id}', detail_path, detail)

        # The watch file may hold the rating as well.
        file_path = f'/download-service/files/activity/{activity_id}'
        fit_bytes = user_day_pull.get_activity_file(activity_id, access_token)
        sessions = read_sessions(fit_bytes)
        save_payload(f'Effort test file session {first_name} {activity_id}', file_path, sessions)


def read_sessions(fit_bytes):
    # Keep every session field as text.
    sessions = []
    fit_stream = io.BytesIO(fit_bytes)
    with fitdecode.FitReader(fit_stream) as fit_reader:
        for frame in fit_reader:
            if frame.frame_type != fitdecode.FIT_FRAME_DATA:
                continue
            if frame.name != 'session':
                continue

            session = {}
            for field in frame.fields:
                session[f'{field.name} #{field.def_num}'] = str(field.value)
            sessions.append(session)

    return sessions


def save_payload(endpoint, path, body):
    row = {'endpoint': endpoint, 'payload': {'path': path, 'body': body}}
    user_day_pull.write_rows(DISCOVERY_TABLE_PATH, [row])


if __name__ == '__main__':
    main()
