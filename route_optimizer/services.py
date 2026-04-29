import csv
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

import requests
from django.conf import settings

MAX_RANGE_MILES = 500
FUEL_EFFICIENCY_MPG = 10
SEARCH_RADIUS_MILES = 65


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


@lru_cache(maxsize=256)
def geocode_location(query: str) -> Tuple[float, float, str]:
    """Geocode user supplied city/address using free OpenStreetMap Nominatim."""
    url = 'https://nominatim.openstreetmap.org/search'
    params = {'q': query, 'format': 'json', 'limit': 1, 'countrycodes': 'us'}
    headers = {'User-Agent': 'spotter-fuel-route-assessment/1.0'}
    response = requests.get(url, params=params, headers=headers, timeout=15)
    response.raise_for_status()
    data = response.json()
    if not data:
        raise ValueError(f'Could not geocode location inside the USA: {query}')
    item = data[0]
    return float(item['lat']), float(item['lon']), item.get('display_name', query)


@lru_cache(maxsize=512)
def reverse_state(lat: float, lon: float) -> str:
    """Get US state code from a route point. Cached to avoid repeated API calls."""
    url = 'https://nominatim.openstreetmap.org/reverse'
    params = {'lat': lat, 'lon': lon, 'format': 'json', 'zoom': 5, 'addressdetails': 1}
    headers = {'User-Agent': 'spotter-fuel-route-assessment/1.0'}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        address = response.json().get('address', {})
        code = address.get('ISO3166-2-lvl4', '')
        if '-' in code:
            return code.split('-')[-1].upper()
    except Exception:
        return ''
    return ''


@lru_cache(maxsize=2048)
def geocode_city_state(city: str, state: str) -> Tuple[float, float]:
    lat, lon, _ = geocode_location(f'{city}, {state}, USA')
    return lat, lon


class FuelRoutePlanner:
    def __init__(self):
        self.csv_path = Path(settings.BASE_DIR) / 'fuel_prices.csv'
        self.stations = self._load_stations()

    def _load_stations(self) -> List[Dict]:
        if not self.csv_path.exists():
            raise FileNotFoundError('fuel_prices.csv not found in project root')

        stations = []
        with open(self.csv_path, newline='', encoding='utf-8-sig') as file:
            reader = csv.DictReader(file)
            for row in reader:
                try:
                    price = float(row['Retail Price'])
                except (TypeError, ValueError):
                    continue
                stations.append({
                    'opis_id': row.get('OPIS Truckstop ID'),
                    'name': row.get('Truckstop Name', '').strip(),
                    'address': row.get('Address', '').strip(),
                    'city': row.get('City', '').strip(),
                    'state': row.get('State', '').strip().upper(),
                    'rack_id': row.get('Rack ID'),
                    'price_per_gallon': round(price, 3),
                })
        return stations

    def _get_route(self, start_lon: float, start_lat: float, finish_lon: float, finish_lat: float) -> Dict:
        # OSRM public demo server: free routing API, no API key needed.
        url = (
            'https://router.project-osrm.org/route/v1/driving/'
            f'{start_lon},{start_lat};{finish_lon},{finish_lat}'
        )
        params = {
            'overview': 'full',
            'geometries': 'geojson',
            'steps': 'false',
            'alternatives': 'false',
        }
        response = requests.get(url, params=params, timeout=25)
        response.raise_for_status()
        data = response.json()
        if data.get('code') != 'Ok' or not data.get('routes'):
            raise ValueError('No route found between the provided locations')
        return data['routes'][0]

    def _distance_markers(self, coordinates: List[List[float]]) -> List[Dict]:
        markers = []
        total = 0.0
        previous = None
        for lon, lat in coordinates:
            if previous:
                total += haversine_miles(previous[1], previous[0], lat, lon)
            markers.append({'lon': lon, 'lat': lat, 'mile': total})
            previous = [lon, lat]
        return markers

    def _sample_route_states(self, markers: List[Dict]) -> Dict[int, str]:
        if not markers:
            return {}
        total_miles = markers[-1]['mile']
        samples = max(8, min(18, int(total_miles // 120) + 1))
        states_by_bucket = {}
        for i in range(samples + 1):
            target = (total_miles * i) / samples
            point = min(markers, key=lambda p: abs(p['mile'] - target))
            state = reverse_state(round(point['lat'], 3), round(point['lon'], 3))
            if state:
                states_by_bucket[int(target // MAX_RANGE_MILES)] = state
        return states_by_bucket

    def _stations_for_state(self, state: str) -> List[Dict]:
        return [station for station in self.stations if station['state'] == state]

    def _choose_fuel_stops(self, markers: List[Dict], total_distance: float) -> List[Dict]:
        stops_needed = math.ceil(total_distance / MAX_RANGE_MILES)
        if stops_needed <= 1:
            # Still suggest one lowest cost station near the trip area for transparency.
            stops_needed = 1

        states_by_bucket = self._sample_route_states(markers)
        fuel_stops = []
        used_ids = set()

        for bucket in range(stops_needed):
            target_mile = min((bucket + 1) * MAX_RANGE_MILES - 40, total_distance)
            state = states_by_bucket.get(bucket) or states_by_bucket.get(bucket + 1) or ''
            candidates = self._stations_for_state(state) if state else []
            if not candidates:
                candidates = self.stations

            station = min(
                (s for s in candidates if s['opis_id'] not in used_ids),
                key=lambda s: s['price_per_gallon'],
                default=min(candidates, key=lambda s: s['price_per_gallon'])
            )
            used_ids.add(station['opis_id'])

            gallons = min(MAX_RANGE_MILES, max(total_distance - (bucket * MAX_RANGE_MILES), 0)) / FUEL_EFFICIENCY_MPG
            cost = gallons * station['price_per_gallon']

            fuel_stops.append({
                'stop_number': bucket + 1,
                'recommended_near_mile': round(target_mile, 2),
                'truckstop_name': station['name'],
                'address': station['address'],
                'city': station['city'],
                'state': station['state'],
                'price_per_gallon': station['price_per_gallon'],
                'estimated_gallons': round(gallons, 2),
                'estimated_cost': round(cost, 2),
            })
        return fuel_stops

    def plan(self, start: str, finish: str) -> Dict:
        start_lat, start_lon, start_display = geocode_location(start)
        finish_lat, finish_lon, finish_display = geocode_location(finish)

        route = self._get_route(start_lon, start_lat, finish_lon, finish_lat)
        coordinates = route['geometry']['coordinates']
        total_distance_miles = route['distance'] / 1609.344
        markers = self._distance_markers(coordinates)
        fuel_stops = self._choose_fuel_stops(markers, total_distance_miles)
        total_fuel_cost = sum(stop['estimated_cost'] for stop in fuel_stops)

        return {
            'start': {'input': start, 'resolved': start_display, 'lat': start_lat, 'lon': start_lon},
            'finish': {'input': finish, 'resolved': finish_display, 'lat': finish_lat, 'lon': finish_lon},
            'assumptions': {
                'vehicle_max_range_miles': MAX_RANGE_MILES,
                'fuel_efficiency_mpg': FUEL_EFFICIENCY_MPG,
                'fuel_price_source': 'fuel_prices.csv provided with the assessment',
                'routing_api': 'OSRM public routing API',
            },
            'total_distance_miles': round(total_distance_miles, 2),
            'fuel_stops': fuel_stops,
            'total_fuel_cost': round(total_fuel_cost, 2),
            'route_map': {
                'type': 'GeoJSON LineString',
                'coordinates': coordinates,
                'osrm_weight_name': route.get('weight_name'),
                'duration_minutes': round(route.get('duration', 0) / 60, 2),
            },
        }
