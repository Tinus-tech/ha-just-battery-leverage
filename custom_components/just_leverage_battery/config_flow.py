"""Config flow for Just Leverage Battery."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    DOMAIN,
    CONF_MARSTEK_DEVICE_ID,
    CONF_CONTROL_BACKEND,
    BACKEND_MODBUS,
    BACKEND_LOCAL_API,
    DEFAULT_CONTROL_BACKEND,
    CONF_PRICE_SENSOR,
    CONF_PRICE_FORECAST_ATTR,
    CONF_CHEAP_HOURS,
    CONF_EXPENSIVE_HOURS,
    CONF_MIN_SOC,
    CONF_MAX_SOC,
    CONF_CHARGE_POWER,
    CONF_DISCHARGE_POWER,
    CONF_STRATEGY,
    CONF_MIN_PRICE_DELTA,
    CONF_ENERGY_TAX,
    CONF_FEED_IN_BONUS_PCT,
    CONF_SALDERING_ACTIVE,
    CONF_GRID_POWER_SENSOR,
    CONF_TARGET_GRID_POWER,
    CONF_PID_KP,
    CONF_PID_KI,
    CONF_PID_KD,
    CONF_PID_DEADBAND,
    CONF_PEAK_SHAVE_LIMIT,
    CONF_TARGET_SOC,
    CONF_TIMED_PERIOD_A_START,
    CONF_TIMED_PERIOD_A_END,
    CONF_TIMED_PERIOD_A_STRATEGY,
    CONF_TIMED_PERIOD_B_ENABLED,
    CONF_TIMED_PERIOD_B_START,
    CONF_TIMED_PERIOD_B_END,
    CONF_TIMED_PERIOD_B_STRATEGY,
    CONF_TIMED_PERIOD_C_ENABLED,
    CONF_TIMED_PERIOD_C_START,
    CONF_TIMED_PERIOD_C_END,
    CONF_TIMED_PERIOD_C_STRATEGY,
    DEFAULT_CHEAP_HOURS,
    DEFAULT_EXPENSIVE_HOURS,
    DEFAULT_MIN_SOC,
    DEFAULT_MAX_SOC,
    DEFAULT_CHARGE_POWER,
    DEFAULT_DISCHARGE_POWER,
    DEFAULT_PRICE_FORECAST_ATTR,
    DEFAULT_STRATEGY,
    DEFAULT_MIN_PRICE_DELTA,
    DEFAULT_ENERGY_TAX,
    DEFAULT_FEED_IN_BONUS_PCT,
    DEFAULT_SALDERING_ACTIVE,
    DEFAULT_TARGET_GRID_POWER,
    DEFAULT_PID_KP,
    DEFAULT_PID_KI,
    DEFAULT_PID_KD,
    DEFAULT_PID_DEADBAND,
    DEFAULT_PEAK_SHAVE_LIMIT,
    DEFAULT_TARGET_SOC,
    DEFAULT_TIMED_PERIOD_A_START,
    DEFAULT_TIMED_PERIOD_A_END,
    DEFAULT_TIMED_PERIOD_A_STRATEGY,
    STRATEGIES,
    TIMED_SUB_STRATEGIES,
)

# Human-readable labels for strategies (English fallback; translated via strings.json)
STRATEGY_LABELS = {
    "arbitrage": "Arbitrage (buy low / sell high)",
    "self_consumption": "Self-consumption (PID controller)",
    "charge_pv": "Solar charging + peak shaving",
    "charge": "Charge to target SOC",
    "sell": "Discharge to minimum SOC",
    "timed": "Schedule (A/B/C periods)",
    "ups": "UPS standby",
    "off": "Off",
}

SUB_STRATEGY_LABELS = {k: v for k, v in STRATEGY_LABELS.items() if k in TIMED_SUB_STRATEGIES}

# Human-readable labels for the control backend (English fallback; translated via strings.json).
# Each label names the companion integration it requires, since picking the wrong
# one with that integration not installed means "battery SOC entity not found" at runtime.
BACKEND_LABELS = {
    BACKEND_MODBUS: "Modbus TCP (requires: Marstek Venus Modbus by ViperRNMC)",
    BACKEND_LOCAL_API: "Local API (requires: Marstek Local API by taurgis)",
}


def _number(min_val, max_val, step, unit=None, mode="box"):
    cfg = selector.NumberSelectorConfig(min=min_val, max=max_val, step=step, mode=mode)
    if unit:
        cfg = selector.NumberSelectorConfig(min=min_val, max=max_val, step=step, mode=mode, unit_of_measurement=unit)
    return selector.NumberSelector(cfg)


def _base_schema(current: dict) -> vol.Schema:
    """Fields common to all strategies."""
    return vol.Schema({
        vol.Required(CONF_CONTROL_BACKEND, default=current.get(CONF_CONTROL_BACKEND, DEFAULT_CONTROL_BACKEND)):
            selector.SelectSelector(selector.SelectSelectorConfig(
                options=[{"value": k, "label": v} for k, v in BACKEND_LABELS.items()],
                mode="dropdown",
            )),
        vol.Required(CONF_MARSTEK_DEVICE_ID, default=current.get(CONF_MARSTEK_DEVICE_ID, "")): str,
        vol.Required(CONF_STRATEGY, default=current.get(CONF_STRATEGY, DEFAULT_STRATEGY)):
            selector.SelectSelector(selector.SelectSelectorConfig(
                options=[{"value": k, "label": v} for k, v in STRATEGY_LABELS.items()],
                mode="dropdown",
            )),
        vol.Optional(CONF_MIN_SOC, default=current.get(CONF_MIN_SOC, DEFAULT_MIN_SOC)):
            _number(5, 50, 5, "%", "slider"),
        vol.Optional(CONF_MAX_SOC, default=current.get(CONF_MAX_SOC, DEFAULT_MAX_SOC)):
            _number(50, 100, 5, "%", "slider"),
        # Capped at 2500W: the Marstek Venus E v3's own Modbus register limit
        # (per ViperRNMC's marstek_modbus driver). A higher configured value
        # here gets silently rejected by the device, which previously could
        # leave the UI showing "charging"/"discharging" with nothing actually
        # happening — see the Modbus write success check in coordinator.py.
        vol.Optional(CONF_CHARGE_POWER, default=current.get(CONF_CHARGE_POWER, DEFAULT_CHARGE_POWER)):
            _number(100, 2500, 100, "W"),
        vol.Optional(CONF_DISCHARGE_POWER, default=current.get(CONF_DISCHARGE_POWER, DEFAULT_DISCHARGE_POWER)):
            _number(100, 2500, 100, "W"),
    })


def _arbitrage_schema(current: dict) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_PRICE_SENSOR, default=current.get(CONF_PRICE_SENSOR, "sensor.zonneplan_current_electricity_tariff")):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
        vol.Optional(CONF_PRICE_FORECAST_ATTR, default=current.get(CONF_PRICE_FORECAST_ATTR, DEFAULT_PRICE_FORECAST_ATTR)): str,
        vol.Optional(CONF_CHEAP_HOURS, default=current.get(CONF_CHEAP_HOURS, DEFAULT_CHEAP_HOURS)):
            _number(1, 12, 1),
        vol.Optional(CONF_EXPENSIVE_HOURS, default=current.get(CONF_EXPENSIVE_HOURS, DEFAULT_EXPENSIVE_HOURS)):
            _number(1, 12, 1),
        vol.Optional(CONF_MIN_PRICE_DELTA, default=current.get(CONF_MIN_PRICE_DELTA, DEFAULT_MIN_PRICE_DELTA)):
            _number(0.0, 0.5, 0.01, "€/kWh"),
        # Feed-in pricing: the price sensor gives the all-in BUY price (tax
        # included). These let the planner back out a realistic SELL price —
        # see sell_price_eur in strategy.py for the exact formula and why this
        # matters once saldering (net metering) ends.
        vol.Optional(CONF_ENERGY_TAX, default=current.get(CONF_ENERGY_TAX, DEFAULT_ENERGY_TAX)):
            _number(0.0, 0.3, 0.001, "€/kWh"),
        vol.Optional(CONF_FEED_IN_BONUS_PCT, default=current.get(CONF_FEED_IN_BONUS_PCT, DEFAULT_FEED_IN_BONUS_PCT)):
            _number(0.0, 0.5, 0.01),
        vol.Optional(CONF_SALDERING_ACTIVE, default=current.get(CONF_SALDERING_ACTIVE, DEFAULT_SALDERING_ACTIVE)):
            selector.BooleanSelector(),
    })


def _pid_schema(current: dict, include_peak_shave: bool = False) -> vol.Schema:
    fields = {
        vol.Required(CONF_GRID_POWER_SENSOR, default=current.get(CONF_GRID_POWER_SENSOR, "")):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
        vol.Optional(CONF_TARGET_GRID_POWER, default=current.get(CONF_TARGET_GRID_POWER, DEFAULT_TARGET_GRID_POWER)):
            _number(-500, 500, 10, "W"),
        vol.Optional(CONF_PID_KP, default=current.get(CONF_PID_KP, DEFAULT_PID_KP)):
            _number(0.0, 5.0, 0.1),
        vol.Optional(CONF_PID_KI, default=current.get(CONF_PID_KI, DEFAULT_PID_KI)):
            _number(0.0, 1.0, 0.01),
        vol.Optional(CONF_PID_KD, default=current.get(CONF_PID_KD, DEFAULT_PID_KD)):
            _number(0.0, 1.0, 0.01),
        vol.Optional(CONF_PID_DEADBAND, default=current.get(CONF_PID_DEADBAND, DEFAULT_PID_DEADBAND)):
            _number(0, 200, 5, "W"),
    }
    if include_peak_shave:
        fields[vol.Optional(CONF_PEAK_SHAVE_LIMIT, default=current.get(CONF_PEAK_SHAVE_LIMIT, DEFAULT_PEAK_SHAVE_LIMIT))] = \
            _number(500, 10000, 100, "W")
    return vol.Schema(fields)


def _target_soc_schema(current: dict) -> vol.Schema:
    return vol.Schema({
        vol.Optional(CONF_TARGET_SOC, default=current.get(CONF_TARGET_SOC, DEFAULT_TARGET_SOC)):
            _number(5, 100, 5, "%", "slider"),
    })


def _timed_schema(current: dict) -> vol.Schema:
    sub_options = [{"value": k, "label": v} for k, v in SUB_STRATEGY_LABELS.items()]
    return vol.Schema({
        # Period A
        vol.Optional(CONF_TIMED_PERIOD_A_START, default=current.get(CONF_TIMED_PERIOD_A_START, DEFAULT_TIMED_PERIOD_A_START)):
            selector.TimeSelector(),
        vol.Optional(CONF_TIMED_PERIOD_A_END, default=current.get(CONF_TIMED_PERIOD_A_END, DEFAULT_TIMED_PERIOD_A_END)):
            selector.TimeSelector(),
        vol.Optional(CONF_TIMED_PERIOD_A_STRATEGY, default=current.get(CONF_TIMED_PERIOD_A_STRATEGY, DEFAULT_TIMED_PERIOD_A_STRATEGY)):
            selector.SelectSelector(selector.SelectSelectorConfig(options=sub_options, mode="dropdown")),
        # Period B
        vol.Optional(CONF_TIMED_PERIOD_B_ENABLED, default=current.get(CONF_TIMED_PERIOD_B_ENABLED, False)):
            selector.BooleanSelector(),
        vol.Optional(CONF_TIMED_PERIOD_B_START, default=current.get(CONF_TIMED_PERIOD_B_START, "06:00:00")):
            selector.TimeSelector(),
        vol.Optional(CONF_TIMED_PERIOD_B_END, default=current.get(CONF_TIMED_PERIOD_B_END, "09:00:00")):
            selector.TimeSelector(),
        vol.Optional(CONF_TIMED_PERIOD_B_STRATEGY, default=current.get(CONF_TIMED_PERIOD_B_STRATEGY, "off")):
            selector.SelectSelector(selector.SelectSelectorConfig(options=sub_options, mode="dropdown")),
        # Period C
        vol.Optional(CONF_TIMED_PERIOD_C_ENABLED, default=current.get(CONF_TIMED_PERIOD_C_ENABLED, False)):
            selector.BooleanSelector(),
        vol.Optional(CONF_TIMED_PERIOD_C_START, default=current.get(CONF_TIMED_PERIOD_C_START, "14:00:00")):
            selector.TimeSelector(),
        vol.Optional(CONF_TIMED_PERIOD_C_END, default=current.get(CONF_TIMED_PERIOD_C_END, "17:00:00")):
            selector.TimeSelector(),
        vol.Optional(CONF_TIMED_PERIOD_C_STRATEGY, default=current.get(CONF_TIMED_PERIOD_C_STRATEGY, "off")):
            selector.SelectSelector(selector.SelectSelectorConfig(options=sub_options, mode="dropdown")),
    })


def _strategy_schema(strategy: str, current: dict) -> vol.Schema | None:
    if strategy == "arbitrage":
        return _arbitrage_schema(current)
    if strategy == "self_consumption":
        return _pid_schema(current, include_peak_shave=False)
    if strategy == "charge_pv":
        return _pid_schema(current, include_peak_shave=True)
    if strategy in ("charge", "sell"):
        return _target_soc_schema(current)
    if strategy == "timed":
        return _timed_schema(current)
    return None  # ups / off: no extra fields


class MarstekBatteryTraderConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the config flow for Just Leverage Battery."""

    VERSION = 1

    def __init__(self):
        self._data: dict = {}

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self._data.update(user_input)
            strategy = user_input.get(CONF_STRATEGY, DEFAULT_STRATEGY)
            if _strategy_schema(strategy, {}) is not None:
                return await self.async_step_strategy_config()
            return self.async_create_entry(title="Just Leverage Battery", data=self._data)

        return self.async_show_form(
            step_id="user",
            data_schema=_base_schema({}),
        )

    async def async_step_strategy_config(self, user_input=None):
        strategy = self._data.get(CONF_STRATEGY, DEFAULT_STRATEGY)
        schema = _strategy_schema(strategy, {})

        if user_input is not None:
            self._data.update(user_input)
            return self.async_create_entry(title="Just Leverage Battery", data=self._data)

        return self.async_show_form(
            step_id="strategy_config",
            data_schema=schema,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return MarstekBatteryTraderOptionsFlow()


class MarstekBatteryTraderOptionsFlow(config_entries.OptionsFlow):
    """Handle options (change settings after setup)."""

    def __init__(self):
        self._data: dict = {}

    def _mark_strategy_override(self) -> None:
        """Signal the strategy select entity that this flow just set a new
        strategy, so it takes that value over whatever it would otherwise
        restore from before the reload this save triggers (see select.py's
        async_added_to_hass). Without this, saving a strategy change here
        gets silently reverted back to the pre-change value once the reload
        completes.
        """
        strategy = self._data.get(CONF_STRATEGY)
        if strategy is not None:
            key = f"{self.config_entry.entry_id}_pending_strategy"
            self.hass.data.setdefault(DOMAIN, {})[key] = strategy

    async def async_step_init(self, user_input=None):
        current = {**self.config_entry.data, **self.config_entry.options}

        if user_input is not None:
            # Carry the full previous config forward so unrelated settings
            # (e.g. the other strategy's params, still stored but unused)
            # survive a base-only save, same as the initial config flow.
            self._data = {**current, **user_input}
            strategy = user_input.get(CONF_STRATEGY, current.get(CONF_STRATEGY, DEFAULT_STRATEGY))
            if _strategy_schema(strategy, current) is not None:
                return await self.async_step_strategy_config()
            self._mark_strategy_override()
            return self.async_create_entry(title="", data=self._data)

        return self.async_show_form(
            step_id="init",
            data_schema=_base_schema(current),
        )

    async def async_step_strategy_config(self, user_input=None):
        strategy = self._data.get(CONF_STRATEGY, DEFAULT_STRATEGY)
        schema = _strategy_schema(strategy, self._data)

        if user_input is not None:
            self._data.update(user_input)
            self._mark_strategy_override()
            return self.async_create_entry(title="", data=self._data)

        return self.async_show_form(
            step_id="strategy_config",
            data_schema=schema,
        )
