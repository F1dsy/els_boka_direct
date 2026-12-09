from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from els_boka_direct.main import app

client = TestClient(app)


def test_machine_listing_is_explicitly_not_implemented() -> None:
    response = client.get("/api/v1/machines")

    assert response.status_code == 501
    assert response.json() == {
        "detail": "Machine status retrieval is not implemented yet"
    }


def test_booking_create_validates_time_range_before_unimplemented_handler() -> None:
    start = datetime.now(timezone.utc)
    invalid_booking = {
        "machine_name": "Vask 1",
        "starts_at": start.isoformat(),
        "ends_at": (start - timedelta(minutes=1)).isoformat(),
    }

    response = client.post("/api/v1/bookings", json=invalid_booking)

    assert response.status_code == 422


def test_valid_booking_request_reaches_explicit_unimplemented_handler() -> None:
    start = datetime.now(timezone.utc)
    booking = {
        "machine_name": "Vask 1",
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(minutes=45)).isoformat(),
    }

    response = client.post("/api/v1/bookings", json=booking)

    assert response.status_code == 501
    assert response.json() == {"detail": "Booking creation is not implemented yet"}


def test_balance_endpoint_is_explicitly_not_implemented() -> None:
    response = client.get("/api/v1/balance")

    assert response.status_code == 501
    assert response.json() == {"detail": "Balance retrieval is not implemented yet"}
