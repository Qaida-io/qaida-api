"""Здания рядом с точкой: GET /nearby."""
from qaida import call

answer = call('/nearby', {'lat': 51.14006, 'lon': 71.4133, 'limit': 2, 'radius_m': 100})
for result in answer['results']:
    print(f"{result['distance_m']} м —", result['full_path_rus'])
