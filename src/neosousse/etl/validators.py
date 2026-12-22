"""Silver-layer validation rules and typed record checks for Neo-Sousse ETL."""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from neosousse.config import SOUSSE_LAT_MAX, SOUSSE_LAT_MIN, SOUSSE_LON_MAX, SOUSSE_LON_MIN

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SENSOR_DATA_QUALITY_VALUES = frozenset({"valid", "suspect", "estimated", "recalibrated"})
INTERVENTION_NATURES = frozenset({"predictive", "corrective", "curative"})
INTERVENTION_STATUSES = frozenset(
    {"planned", "in_progress", "pending_validation", "validated", "rejected", "cancelled"}
)
INTERVENTION_ROLES = frozenset({"performer", "validator"})
AI_VERDICTS = frozenset({"approved", "rejected", "manual_review"})
CONSULTATION_THEMES = frozenset(
    {"mobility", "environment", "waste", "energy", "lighting", "urban_planning"}
)
PARTICIPATION_CHANNELS = frozenset({"mobile_app", "web", "in_person_workshop", "urban_kiosk"})
ECO_ACTION_TYPES = frozenset(
    {"low_carbon_trip", "waste_report", "energy_challenge", "composting", "carpooling"}
)
VALIDATION_SOURCES = frozenset({"automatic", "sensor", "moderator", "self_reported"})
VEHICLE_STATUSES = frozenset({"in_service", "charging", "maintenance", "out_of_service"})
SENSOR_STATUSES = frozenset({"active", "maintenance", "out_of_service"})
OWNER_TYPES = frozenset({"municipality", "private"})


@dataclass(slots=True)
class RejectRecord:
    """Quarantined record to be persisted in `ops.etl_reject`."""

    source_file: str
    line_number: int
    rule_code: str
    error_detail: str
    raw_payload: dict[str, Any]


def parse_bool(value: Any) -> bool | None:
    """Parse boolean strings from CSV/JSON."""
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def parse_uuid(value: Any) -> str | None:
    """Validate and normalize a UUID string."""
    if value is None or str(value).strip() == "":
        return None
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, TypeError):
        return None


def parse_timestamp(value: Any) -> datetime | None:
    """Parse ISO-8601 timestamp into timezone-aware UTC datetime."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except ValueError:
        return None


def parse_date(value: Any) -> date | None:
    """Parse ISO date string (YYYY-MM-DD)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse_float(value: Any) -> float | None:
    """Parse a finite floating-point number."""
    if value is None or str(value).strip() == "":
        return None
    try:
        num = float(value)
    except (ValueError, TypeError):
        return None
    if not math.isfinite(num):
        return None
    return num


def parse_int(value: Any) -> int | None:
    """Parse an integer value."""
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def in_sousse_bbox(lat: float, lon: float) -> bool:
    """Return True if coordinates fall inside the Sousse bounding box."""
    return SOUSSE_LAT_MIN <= lat <= SOUSSE_LAT_MAX and SOUSSE_LON_MIN <= lon <= SOUSSE_LON_MAX


def validate_sensor_reading_row(
    raw: dict[str, Any],
    *,
    source_file: str,
    line_number: int,
    sensor_type_by_id: dict[str, int],
    metric_info_by_code: dict[str, tuple[int, int, float, float]],
    max_allowed_ts: datetime | None = None,
) -> tuple[tuple[Any, ...] | None, RejectRecord | None]:
    """Validate one raw sensor reading JSON object.

    Returns `(db_tuple, None)` on success or `(None, RejectRecord)` on failure.
    `db_tuple` shape: `(ts, sensor_id, metric_type_id, value, data_quality)`.
    """
    required = ("ts", "sensor_id", "metric_code", "value")
    if any(k not in raw or raw[k] is None or str(raw[k]).strip() == "" for k in required):
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Missing required sensor reading field", raw
        )

    sensor_id = parse_uuid(raw["sensor_id"])
    if sensor_id is None:
        return None, RejectRecord(
            source_file,
            line_number,
            "MALFORMED_ROW",
            f"Invalid sensor_id UUID: {raw['sensor_id']}",
            raw,
        )
    if sensor_id not in sensor_type_by_id:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown sensor_id: {sensor_id}", raw
        )

    metric_code = str(raw["metric_code"]).strip()
    if metric_code not in metric_info_by_code:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown metric_code: {metric_code}", raw
        )

    metric_type_id, metric_st_id, min_val, max_val = metric_info_by_code[metric_code]
    sensor_st_id = sensor_type_by_id[sensor_id]
    if sensor_st_id != metric_st_id:
        return None, RejectRecord(
            source_file,
            line_number,
            "METRIC_SENSOR_MISMATCH",
            f"Metric {metric_code} (sensor_type_id={metric_st_id}) incompatible "
            f"with sensor {sensor_id} (sensor_type_id={sensor_st_id})",
            raw,
        )

    ts = parse_timestamp(raw["ts"])
    if ts is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", f"Invalid timestamp: {raw['ts']}", raw
        )
    cutoff = max_allowed_ts or (datetime.now(UTC) + timedelta(hours=2))
    if ts > cutoff:
        return None, RejectRecord(
            source_file,
            line_number,
            "FUTURE_TIMESTAMP",
            f"Timestamp {ts.isoformat()} exceeds allowed cutoff",
            raw,
        )

    val = parse_float(raw["value"])
    if val is None:
        return None, RejectRecord(
            source_file,
            line_number,
            "MALFORMED_ROW",
            f"Non-finite/invalid value: {raw['value']}",
            raw,
        )
    if val < min_val or val > max_val:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Value {val} for {metric_code} outside valid range [{min_val}, {max_val}]",
            raw,
        )

    dq = str(raw.get("data_quality") or "valid").strip().lower()
    if dq not in SENSOR_DATA_QUALITY_VALUES:
        return None, RejectRecord(
            source_file, line_number, "ENUM_VIOLATION", f"Invalid data_quality: {dq}", raw
        )

    return (ts, sensor_id, metric_type_id, val, dq), None


def validate_vehicle_position_row(
    raw: dict[str, Any],
    *,
    source_file: str,
    line_number: int,
    vehicle_id_by_plate: dict[str, str],
    max_allowed_ts: datetime | None = None,
) -> tuple[tuple[Any, ...] | None, RejectRecord | None]:
    """Validate one raw autonomous vehicle GPS ping."""
    required = ("ts", "license_plate", "latitude", "longitude", "speed_kmh", "energy_level_pct")
    if any(k not in raw or raw[k] is None or str(raw[k]).strip() == "" for k in required):
        return None, RejectRecord(
            source_file,
            line_number,
            "MALFORMED_ROW",
            "Missing required vehicle position field",
            raw,
        )

    plate = str(raw["license_plate"]).strip()
    if plate not in vehicle_id_by_plate:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown license_plate: {plate}", raw
        )

    ts = parse_timestamp(raw["ts"])
    if ts is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", f"Invalid timestamp: {raw['ts']}", raw
        )
    cutoff = max_allowed_ts or (datetime.now(UTC) + timedelta(hours=2))
    if ts > cutoff:
        return None, RejectRecord(
            source_file,
            line_number,
            "FUTURE_TIMESTAMP",
            f"Timestamp {ts.isoformat()} in the future",
            raw,
        )

    lat = parse_float(raw["latitude"])
    lon = parse_float(raw["longitude"])
    if lat is None or lon is None or not in_sousse_bbox(lat, lon):
        return None, RejectRecord(
            source_file,
            line_number,
            "GEO_BOUNDS_VIOLATION",
            f"Coordinates ({raw['latitude']}, {raw['longitude']}) outside Sousse bbox",
            raw,
        )

    speed = parse_float(raw["speed_kmh"])
    if speed is None or not (0.0 <= speed <= 180.0):
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Invalid speed_kmh: {raw['speed_kmh']}",
            raw,
        )

    heading: float | None = None
    if raw.get("heading_deg") not in (None, ""):
        heading = parse_float(raw["heading_deg"])
        if heading is None or not (0.0 <= heading < 360.0):
            return None, RejectRecord(
                source_file,
                line_number,
                "RANGE_VIOLATION",
                f"Invalid heading_deg: {raw['heading_deg']}",
                raw,
            )

    energy = parse_float(raw["energy_level_pct"])
    if energy is None or not (0.0 <= energy <= 100.0):
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Invalid energy_level_pct: {raw['energy_level_pct']}",
            raw,
        )

    pax = parse_int(raw.get("passenger_count", 0))
    if pax is None or pax < 0:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Invalid passenger_count: {raw.get('passenger_count')}",
            raw,
        )

    return (ts, vehicle_id_by_plate[plate], lat, lon, speed, heading, energy, pax), None


def validate_citizen_row(
    raw: dict[str, Any],
    *,
    source_file: str,
    line_number: int,
    district_id_by_code: dict[str, int],
) -> tuple[tuple[Any, ...] | None, RejectRecord | None]:
    """Validate one raw citizen record (including Law 2004-63 consent consistency)."""
    cid = parse_uuid(raw.get("citizen_id"))
    if cid is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid citizen_id UUID", raw
        )

    email = str(raw.get("email") or "").strip()
    if not EMAIL_RE.match(email):
        return None, RejectRecord(
            source_file, line_number, "INVALID_EMAIL", f"Invalid email: {email}", raw
        )

    d_code = str(raw.get("district_code") or "").strip()
    if d_code not in district_id_by_code:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown district_code: {d_code}", raw
        )

    consent = parse_bool(raw.get("data_consent"))
    if consent is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid data_consent boolean", raw
        )

    consented_at = parse_timestamp(raw.get("consented_at"))
    if consent and consented_at is None:
        return None, RejectRecord(
            source_file,
            line_number,
            "CONSENT_TIMESTAMP_MISSING",
            "data_consent=true requires consented_at",
            raw,
        )
    if not consent and consented_at is not None:
        return None, RejectRecord(
            source_file,
            line_number,
            "CONSENT_TIMESTAMP_MISMATCH",
            "data_consent=false must have NULL consented_at",
            raw,
        )

    registered_at = parse_timestamp(raw.get("registered_at"))
    if registered_at is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid registered_at", raw
        )

    return (
        cid,
        str(raw.get("analytic_pseudonym") or "").strip(),
        str(raw.get("last_name") or "").strip(),
        str(raw.get("first_name") or "").strip(),
        str(raw.get("address") or "").strip() or None,
        district_id_by_code[d_code],
        str(raw.get("phone") or "").strip() or None,
        email,
        consent,
        consented_at,
        registered_at,
    ), None


def validate_intervention_row(
    raw: dict[str, Any],
    *,
    source_file: str,
    line_number: int,
    sensor_type_by_id: dict[str, int],
    sensor_type_id_by_code: dict[str, int],
    cost_ref_by_key: dict[tuple[int, int], int],
) -> tuple[tuple[Any, ...] | None, RejectRecord | None]:
    """Validate one maintenance intervention row."""
    int_id = parse_uuid(raw.get("intervention_id"))
    sensor_id = parse_uuid(raw.get("sensor_id"))
    if int_id is None or sensor_id is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid intervention/sensor UUID", raw
        )
    if sensor_id not in sensor_type_by_id:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown sensor_id: {sensor_id}", raw
        )

    nature = str(raw.get("nature") or "").strip().lower()
    if nature not in INTERVENTION_NATURES:
        return None, RejectRecord(
            source_file, line_number, "ENUM_VIOLATION", f"Invalid nature: {nature}", raw
        )

    status = str(raw.get("status") or "").strip().lower()
    if status not in INTERVENTION_STATUSES:
        return None, RejectRecord(
            source_file, line_number, "ENUM_VIOLATION", f"Invalid status: {status}", raw
        )

    started_at = parse_timestamp(raw.get("started_at"))
    if started_at is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid started_at", raw
        )

    ended_raw = raw.get("ended_at")
    ended_at = parse_timestamp(ended_raw) if ended_raw not in (None, "") else None
    if ended_raw not in (None, "") and ended_at is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid ended_at", raw
        )
    if ended_at is not None and ended_at <= started_at:
        return None, RejectRecord(
            source_file,
            line_number,
            "INVALID_TEMPORAL_ORDER",
            "ended_at must be strictly after started_at",
            raw,
        )

    cost = parse_float(raw.get("cost_tnd"))
    if cost is None or cost < 0:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Negative/invalid cost_tnd: {raw.get('cost_tnd')}",
            raw,
        )

    co2 = parse_float(raw.get("co2_impact_kg"))
    if co2 is None or co2 < 0:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Negative/invalid co2_impact_kg: {raw.get('co2_impact_kg')}",
            raw,
        )

    ref_year = parse_int(raw.get("cost_ref_year"))
    st_code = str(raw.get("sensor_type_code") or "").strip()
    st_id = sensor_type_id_by_code.get(st_code, sensor_type_by_id[sensor_id])
    if st_id != sensor_type_by_id[sensor_id] or (st_id, ref_year) not in cost_ref_by_key:
        return None, RejectRecord(
            source_file,
            line_number,
            "COST_REF_MISMATCH",
            f"Missing/mismatched maintenance_cost_ref for sensor_type={st_code} year={ref_year}",
            raw,
        )

    return (
        int_id,
        sensor_id,
        cost_ref_by_key[(st_id, ref_year)],
        nature,
        started_at,
        ended_at,
        round(cost, 2),
        round(co2, 3),
        status,
        str(raw.get("description") or "").strip() or None,
    ), None


def validate_participation_row(
    raw: dict[str, Any],
    *,
    source_file: str,
    line_number: int,
    known_citizen_ids: set[str],
    consultation_windows: dict[str, tuple[datetime, datetime]],
) -> tuple[tuple[Any, ...] | None, RejectRecord | None]:
    """Validate one consultation participation row against consultation dates."""
    part_id = parse_uuid(raw.get("participation_id"))
    cit_id = parse_uuid(raw.get("citizen_id"))
    con_id = parse_uuid(raw.get("consultation_id"))
    if not part_id or not cit_id or not con_id:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid UUID in participation row", raw
        )
    if cit_id not in known_citizen_ids:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown citizen_id: {cit_id}", raw
        )
    if con_id not in consultation_windows:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown consultation_id: {con_id}", raw
        )

    p_at = parse_timestamp(raw.get("participated_at"))
    if p_at is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid participated_at", raw
        )

    opens_at, closes_at = consultation_windows[con_id]
    if p_at < opens_at or p_at > closes_at:
        return None, RejectRecord(
            source_file,
            line_number,
            "OUTSIDE_CONSULTATION_WINDOW",
            f"participated_at {p_at.isoformat()} outside "
            f"[{opens_at.isoformat()}, {closes_at.isoformat()}]",
            raw,
        )

    channel = str(raw.get("channel") or "").strip().lower()
    if channel not in PARTICIPATION_CHANNELS:
        return None, RejectRecord(
            source_file, line_number, "ENUM_VIOLATION", f"Invalid channel: {channel}", raw
        )

    return (
        part_id,
        cit_id,
        con_id,
        p_at,
        channel,
        str(raw.get("summary_opinion") or "").strip() or None,
    ), None


def validate_vehicle_trip_row(
    raw: dict[str, Any],
    *,
    source_file: str,
    line_number: int,
    vehicle_info_by_plate: dict[str, tuple[str, int]],
    station_id_by_code: dict[str, int],
    energy_id_by_code: dict[str, int],
    factor_id_by_key: dict[tuple[int, int], int],
) -> tuple[tuple[Any, ...] | None, RejectRecord | None]:
    """Validate one autonomous vehicle trip row."""
    trip_id = parse_uuid(raw.get("trip_id"))
    if trip_id is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid trip_id UUID", raw
        )

    plate = str(raw.get("license_plate") or "").strip()
    if plate not in vehicle_info_by_plate:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", f"Unknown license_plate: {plate}", raw
        )
    vehicle_id, veh_energy_id = vehicle_info_by_plate[plate]

    o_code = str(raw.get("origin_station_code") or "").strip()
    d_code = str(raw.get("destination_station_code") or "").strip()
    if o_code not in station_id_by_code or d_code not in station_id_by_code:
        return None, RejectRecord(
            source_file, line_number, "UNKNOWN_FK", "Unknown origin/destination station", raw
        )
    if o_code == d_code:
        return None, RejectRecord(
            source_file,
            line_number,
            "SAME_ORIGIN_DESTINATION",
            f"Origin equals destination ({o_code})",
            raw,
        )

    departed = parse_timestamp(raw.get("departed_at"))
    arrived = parse_timestamp(raw.get("arrived_at"))
    if departed is None or arrived is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid departed_at/arrived_at", raw
        )
    if arrived <= departed:
        return None, RejectRecord(
            source_file,
            line_number,
            "INVALID_TEMPORAL_ORDER",
            "arrived_at must be strictly after departed_at",
            raw,
        )

    dist = parse_float(raw.get("distance_km"))
    energy = parse_float(raw.get("energy_consumed_kwh"))
    pax = parse_int(raw.get("total_passengers"))
    if dist is None or dist <= 0:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Invalid distance_km: {raw.get('distance_km')}",
            raw,
        )
    if energy is None or energy < 0:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Invalid energy_consumed_kwh: {raw.get('energy_consumed_kwh')}",
            raw,
        )
    if pax is None or pax < 0:
        return None, RejectRecord(
            source_file,
            line_number,
            "RANGE_VIOLATION",
            f"Invalid total_passengers: {raw.get('total_passengers')}",
            raw,
        )

    f_year = parse_int(raw.get("factor_year"))
    base_code = str(raw.get("baseline_energy_code") or "thermal_reference").strip()
    base_energy_id = energy_id_by_code.get(base_code)
    if f_year is None or base_energy_id is None:
        return None, RejectRecord(
            source_file, line_number, "MALFORMED_ROW", "Invalid emission factor metadata", raw
        )

    vf_id = factor_id_by_key.get((veh_energy_id, f_year))
    bf_id = factor_id_by_key.get((base_energy_id, f_year))
    if vf_id is None or bf_id is None:
        return None, RejectRecord(
            source_file,
            line_number,
            "EMISSION_FACTOR_MISMATCH",
            f"Missing emission factor for year={f_year}",
            raw,
        )

    return (
        trip_id,
        vehicle_id,
        station_id_by_code[o_code],
        station_id_by_code[d_code],
        departed,
        arrived,
        round(dist, 3),
        round(energy, 3),
        pax,
        vf_id,
        bf_id,
    ), None
