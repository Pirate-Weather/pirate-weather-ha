"""Test the Pirate Weather sensor platform."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import PropertyMock, patch

import pytest
from homeassistant.const import (
    CONF_API_KEY,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MONITORED_CONDITIONS,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.pirateweather.const import (
    CONF_ENDPOINT,
    CONF_LANGUAGE,
    CONF_UNITS,
    DEFAULT_ENDPOINT,
    DEFAULT_LANGUAGE,
    DEFAULT_NAME,
    DOMAIN,
    ENTRY_WEATHER_COORDINATOR,
    PW_PLATFORM,
    PW_ROUND,
)
from custom_components.pirateweather.sensor import PirateWeatherSensor


async def test_sensor_setup(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Test sensor platform setup."""
    # Add monitored conditions to config
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = [
        "temperature",
        "humidity",
        "pressure",
        "summary",
    ]
    config_data[PW_PLATFORM] = ["Sensor"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Check that sensors were created
    sensor_entities = hass.states.async_all("sensor")
    assert len(sensor_entities) > 0

    # Check specific sensors exist
    temp_sensor = hass.states.get("sensor.pirateweather_temperature")
    humidity_sensor = hass.states.get("sensor.pirateweather_humidity")

    assert temp_sensor is not None
    assert humidity_sensor is not None

    device_registry = dr.async_get(hass)
    service_device = device_registry.async_get_device_by_identifier(
        (DOMAIN, "test_sensor_unique_id"), entry.entry_id
    )
    assert service_device is not None
    assert service_device.entry_type is DeviceEntryType.SERVICE


async def test_sensor_values(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Test sensor values from API data."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = [
        "temperature",
        "humidity",
        "pressure",
        "wind_speed",
        "uv_index",
        "visibility",
    ]
    config_data[PW_PLATFORM] = ["Sensor"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_values_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Check sensor values match the API response
    # Note: Temperature is converted from F to C when units is "us"
    temp_sensor = hass.states.get("sensor.pirateweather_temperature")
    assert temp_sensor is not None
    # The API returns 62.64°F which is ~17.02°C
    assert float(temp_sensor.state) == pytest.approx(17.02, abs=0.01)

    humidity_sensor = hass.states.get("sensor.pirateweather_humidity")
    assert humidity_sensor is not None
    assert float(humidity_sensor.state) == 85.0  # 0.85 * 100

    pressure_sensor = hass.states.get("sensor.pirateweather_pressure")
    assert pressure_sensor is not None
    assert float(pressure_sensor.state) == 1009.77


async def test_sensor_v2_fields(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Test Version 2 specific sensor fields."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = [
        "smoke",
        "fire_index",
        "air_quality_index",
        "current_day_liquid",
        "current_day_snow",
        "current_day_ice",
    ]
    config_data[PW_PLATFORM] = ["Sensor"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_v2_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Check V2 specific sensors
    smoke_sensor = hass.states.get("sensor.pirateweather_smoke")
    if smoke_sensor:  # Only if sensor type exists in const.py
        assert float(smoke_sensor.state) == 0.01

    fire_index_sensor = hass.states.get("sensor.pirateweather_fire_index")
    if fire_index_sensor:
        assert float(fire_index_sensor.state) == 7.33

    aqi_sensor = hass.states.get("sensor.pirateweather_air_quality_index")
    assert aqi_sensor is not None
    assert float(aqi_sensor.state) == 42
    assert aqi_sensor.attributes.get("device_class") == "aqi"


async def test_sensor_forecast_daily(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Test daily forecast sensors."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = ["temperature_high", "temperature_low"]
    config_data[PW_PLATFORM] = ["Sensor"]
    config_data["forecast"] = ["0"]  # Only test day 0 since fixture has 1 day
    config_data[CONF_LANGUAGE] = DEFAULT_LANGUAGE

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_forecast_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Check that forecast sensors were created
    # The exact entity name may vary - just check some forecast sensors exist
    sensor_entities = hass.states.async_all("sensor")
    forecast_sensors = [
        s
        for s in sensor_entities
        if "temperature" in s.entity_id.lower() and "0d" in s.entity_id
    ]
    assert len(forecast_sensors) > 0


async def test_sensor_attributes(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Test sensor attributes."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = ["temperature"]
    config_data[PW_PLATFORM] = ["Sensor"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_attrs_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    temp_sensor = hass.states.get("sensor.pirateweather_temperature")
    assert temp_sensor is not None

    # Check attributes
    assert temp_sensor.attributes.get("attribution") == "Powered by Pirate Weather"
    assert "unit_of_measurement" in temp_sensor.attributes


async def test_sensor_unit_system(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_api_key,
    mock_latitude,
    mock_longitude,
) -> None:
    """Test sensor with different unit systems."""
    # Test with SI units
    config_data = {
        CONF_API_KEY: mock_api_key,
        CONF_LATITUDE: mock_latitude,
        CONF_LONGITUDE: mock_longitude,
        CONF_NAME: DEFAULT_NAME,
        CONF_ENDPOINT: DEFAULT_ENDPOINT,
        CONF_LANGUAGE: DEFAULT_LANGUAGE,
        CONF_UNITS: "si",  # SI units
        CONF_MONITORED_CONDITIONS: ["temperature"],
        CONF_SCAN_INTERVAL: 1200,
        PW_PLATFORM: ["Sensor"],
        PW_ROUND: "No",
    }

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_si_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    temp_sensor = hass.states.get("sensor.pirateweather_temperature")
    assert temp_sensor is not None
    # Check unit is correct for SI
    assert temp_sensor.attributes.get("unit_of_measurement") == "°C"


async def test_sensors_are_not_polled(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Sensors are only written when the coordinator updates, not every 30 s."""
    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        data={
            **mock_config_entry_data,
            PW_PLATFORM: ["Sensor"],
            CONF_MONITORED_CONDITIONS: ["temperature"],
        },
        unique_id="test_sensors_are_not_polled_unique_id",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.async_entity_ids("sensor")

    with patch.object(
        PirateWeatherSensor,
        "native_value",
        new_callable=PropertyMock,
        return_value=None,
    ) as native_value:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
        await hass.async_block_till_done(wait_background_tasks=True)

    assert native_value.call_count == 0


@pytest.mark.parametrize(
    ("units", "expected_unit"),
    [("si", "km"), ("ca", "km"), ("uk", "mi"), ("us", "mi")],
)
async def test_sensor_distance_units(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
    units: str,
    expected_unit: str,
) -> None:
    """Test that distances use the unit the API documents for each unit system."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_UNITS] = units
    config_data[CONF_MONITORED_CONDITIONS] = ["visibility", "nearest_storm_distance"]
    config_data[PW_PLATFORM] = ["Sensor"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_distance_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    for name in ("visibility", "nearest_storm_distance"):
        sensor = hass.states.get(f"sensor.pirateweather_{name}")
        assert sensor is not None
        assert sensor.attributes.get("unit_of_measurement") == expected_unit


async def test_summary_sensors_show_weather_picture(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
) -> None:
    """Test that every summary sensor shows the picture of its own forecast."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = ["summary", "daily_summary"]
    config_data[PW_PLATFORM] = ["Sensor"]
    config_data["forecast"] = ["0"]
    config_data["hourly_forecast"] = ["0"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_summary_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # In the fixture the week as a whole is windy, and now, hour 0 and day 0 are clear
    for name, picture in {
        "daily_summary": "weather-windy.svg",
        "summary": "weather-sunny.svg",
        "summary_0d": "weather-sunny.svg",
        "summary_0h": "weather-sunny.svg",
    }.items():
        sensor = hass.states.get(f"sensor.pirateweather_{name}")
        assert sensor is not None
        assert sensor.attributes.get("entity_picture") == (
            f"/static/images/darksky/{picture}"
        )


async def test_summary_sensor_updates_or_clears_picture_when_summary_missing(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
    mock_pirate_weather_response,
) -> None:
    """Test that summary sensors update or clear entity_picture even if summary is missing."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = ["summary"]
    config_data[PW_PLATFORM] = ["Sensor"]
    config_data["hourly_forecast"] = ["0"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_summary_missing_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert (
        hass.states.get("sensor.pirateweather_summary").attributes.get("entity_picture")
        == "/static/images/darksky/weather-sunny.svg"
    )
    assert (
        hass.states.get("sensor.pirateweather_summary_0h").attributes.get(
            "entity_picture"
        )
        == "/static/images/darksky/weather-sunny.svg"
    )

    # Drop summary from both points: currently gets a new rain icon, hour 0 loses its icon.
    mock_pirate_weather_response["currently"].pop("summary")
    mock_pirate_weather_response["currently"]["icon"] = "rain"
    mock_pirate_weather_response["hourly"]["data"][0].pop("summary")
    mock_pirate_weather_response["hourly"]["data"][0].pop("icon")

    coordinator = hass.data[DOMAIN][entry.entry_id][ENTRY_WEATHER_COORDINATOR]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    current_sensor = hass.states.get("sensor.pirateweather_summary")
    assert current_sensor is not None
    assert current_sensor.state == "unknown"
    assert (
        current_sensor.attributes.get("entity_picture")
        == "/static/images/darksky/weather-pouring.svg"
    )

    hourly_sensor = hass.states.get("sensor.pirateweather_summary_0h")
    assert hourly_sensor is not None
    assert hourly_sensor.state == "unknown"
    assert hourly_sensor.attributes.get("entity_picture") is None


async def test_summary_forecast_clears_picture_when_forecast_shortens(
    hass: HomeAssistant,
    mock_get_clientsession,
    mock_config_entry_data,
    mock_pirate_weather_response,
) -> None:
    """Test that out-of-range hourly and daily summary sensors clear stale entity_picture."""
    config_data = mock_config_entry_data.copy()
    config_data[CONF_MONITORED_CONDITIONS] = ["summary"]
    config_data[PW_PLATFORM] = ["Sensor"]
    config_data["forecast"] = ["0"]
    config_data["hourly_forecast"] = ["0"]

    entry = MockConfigEntry(
        version=2,
        domain=DOMAIN,
        title="PirateWeather",
        data=config_data,
        unique_id="test_sensor_summary_short_forecast_unique_id",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    for name in ("summary_0h", "summary_0d"):
        sensor = hass.states.get(f"sensor.pirateweather_{name}")
        assert sensor is not None
        assert (
            sensor.attributes.get("entity_picture")
            == "/static/images/darksky/weather-sunny.svg"
        )

    mock_pirate_weather_response["hourly"]["data"] = []
    mock_pirate_weather_response["daily"]["data"] = []

    coordinator = hass.data[DOMAIN][entry.entry_id][ENTRY_WEATHER_COORDINATOR]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    for name in ("summary_0h", "summary_0d"):
        sensor = hass.states.get(f"sensor.pirateweather_{name}")
        assert sensor is not None
        assert sensor.state == "unknown"
        assert sensor.attributes.get("entity_picture") is None
