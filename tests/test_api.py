import os
import requests

BASE = os.getenv("BASE_URL", "http://localhost:8080")


def test_create_car_requires_auth():
    r = requests.post(f"{BASE}/api/cars", json={"brand": "T", "model": "M", "price_per_day": 100})
    assert r.status_code == 401


def test_create_car_and_get():
    user = {"username": "ci_user", "password": "ci_password", "email": "ci@example.com"}
    requests.post(f"{BASE}/auth/register", json=user)
    r = requests.post(
        f"{BASE}/api/cars",
        json={"brand": "Toyota", "model": "Camry", "price_per_day": 5000},
        auth=("ci_user", "ci_password"),
    )
    assert r.status_code == 201, r.text
    car_id = r.json()["id"]
    g = requests.get(f"{BASE}/api/cars/{car_id}")
    assert g.status_code == 200
    assert g.json()["brand"] == "Toyota"


def test_get_missing_car_404():
    r = requests.get(f"{BASE}/api/cars/999999")
    assert r.status_code == 404