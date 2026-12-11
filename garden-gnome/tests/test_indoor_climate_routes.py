"""The indoor climate settings round-trip, and the read answers for its owner only."""
from tests.test_scoping import iso  # noqa: F401

NEW = "/growing-areas"


def test_indoor_settings_round_trip_through_patch(iso):  # noqa: F811
    body = {"indoor_setting": "living_space", "indoor_use": "winter_only",
            "heat_source": "radiator", "day_temp_f": 68, "night_temp_f": 60,
            "humidifier": False, "window_facing": "south"}
    r = iso.client.patch(f"{NEW}/{iso.a['env_id']}", headers=iso.a["headers"], json=body)
    assert r.status_code == 200, r.text
    for k, v in body.items():
        assert r.json()[k] == v


def test_an_implausible_thermostat_is_refused(iso):  # noqa: F811
    r = iso.client.patch(f"{NEW}/{iso.a['env_id']}", headers=iso.a["headers"],
                         json={"day_temp_f": 140})
    assert r.status_code == 422


def test_a_new_area_has_said_nothing_about_its_climate(iso):  # noqa: F811
    body = iso.client.get(f"{NEW}/{iso.a['env_id']}", headers=iso.a["headers"]).json()
    assert body["indoor_setting"] is None and body["day_temp_f"] is None
    assert body["humidifier"] is None


def test_the_read_lists_what_is_missing_without_a_location(iso):  # noqa: F811
    r = iso.client.get(f"{NEW}/{iso.a['env_id']}/indoor-climate", headers=iso.a["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["applies"] is True and body["configured"] is False
    assert "day_temp_f" in body["missing"]


def test_the_read_is_scoped_to_its_owner(iso):  # noqa: F811
    r = iso.client.get(f"{NEW}/{iso.b['env_id']}/indoor-climate", headers=iso.a["headers"])
    assert r.status_code == 404


def test_an_outdoor_area_says_it_does_not_apply(iso):  # noqa: F811
    iso.client.patch(f"{NEW}/{iso.a['env_id']}", headers=iso.a["headers"],
                     json={"temp_exposure": "outdoor"})
    r = iso.client.get(f"{NEW}/{iso.a['env_id']}/indoor-climate", headers=iso.a["headers"])
    assert r.json() == {"applies": False}
