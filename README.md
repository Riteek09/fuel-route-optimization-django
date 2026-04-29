# Spotter Backend Django Engineer Assessment

Django REST API that accepts a USA start and finish location, generates a driving route, recommends cost-effective fuel stops using the provided fuel price CSV, and calculates total fuel spend.

## Assignment Coverage

- Accepts start and finish locations within the USA
- Uses a free routing API: OSRM public route API
- Returns route map data as GeoJSON coordinates
- Uses the provided `fuel_prices.csv`
- Vehicle range assumption: 500 miles
- Fuel efficiency assumption: 10 miles per gallon
- Returns fuel stops and total estimated fuel cost

## Tech Stack

- Python
- Django 5
- Django REST Framework
- Requests
- OSRM routing API
- OpenStreetMap Nominatim geocoding

## Setup

```bash
python -m venv venv
```

Windows:

```bash
venv\Scripts\activate
```

Mac/Linux:

```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run server:

```bash
python manage.py runserver
```

Health check:

```bash
http://127.0.0.1:8000/
```

## API Endpoint

```http
POST http://127.0.0.1:8000/api/route-fuel-plan/
```

Headers:

```http
Content-Type: application/json
```

Sample body:

```json
{
  "start": "New York, NY",
  "finish": "Chicago, IL"
}
```

Another test body:

```json
{
  "start": "Los Angeles, CA",
  "finish": "Dallas, TX"
}
```

## Sample Response Structure

```json
{
  "start": {},
  "finish": {},
  "assumptions": {
    "vehicle_max_range_miles": 500,
    "fuel_efficiency_mpg": 10
  },
  "total_distance_miles": 790.5,
  "fuel_stops": [
    {
      "stop_number": 1,
      "recommended_near_mile": 460,
      "truckstop_name": "Example Truck Stop",
      "city": "Example City",
      "state": "OH",
      "price_per_gallon": 3.29,
      "estimated_gallons": 50,
      "estimated_cost": 164.5
    }
  ],
  "total_fuel_cost": 260.0,
  "route_map": {
    "type": "GeoJSON LineString",
    "coordinates": []
  }
}
```

## Algorithm Summary

1. Geocode start and finish locations using OpenStreetMap Nominatim.
2. Fetch the driving route from OSRM using one routing API call.
3. Convert route distance from meters to miles.
4. Load fuel stations from the provided CSV file.
5. Split the route into fuel segments based on 500-mile maximum vehicle range.
6. Select the cheapest fuel station from the route state/segment area.
7. Calculate fuel cost using 10 MPG.
8. Return route map coordinates, fuel stops, and total cost.

## Notes

The provided CSV does not include latitude and longitude for stations. Therefore, the solution uses route state sampling and station state matching to recommend cost-effective fuel stops while keeping routing API usage low.
