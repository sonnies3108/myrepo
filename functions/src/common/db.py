import logging
import os
import ssl
from datetime import timezone

import pg8000.dbapi

logger = logging.getLogger(__name__)

_conn = None
_schema_ready = False

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS measurements (
        message_id     UUID PRIMARY KEY,
        sensor_id      TEXT             NOT NULL,
        sensor_type    TEXT             NOT NULL
                       CHECK (sensor_type IN ('temperature', 'humidity', 'light', 'camera')),
        value          DOUBLE PRECISION NOT NULL,
        unit           TEXT             NOT NULL,
        raw_value      DOUBLE PRECISION NOT NULL,
        raw_unit       TEXT             NOT NULL,
        lat            DOUBLE PRECISION NOT NULL,
        lon            DOUBLE PRECISION NOT NULL,
        measured_at    TIMESTAMPTZ      NOT NULL,
        received_at    TIMESTAMPTZ      NOT NULL,
        processed_at   TIMESTAMPTZ      NOT NULL DEFAULT now(),
        delta          DOUBLE PRECISION,
        is_anomaly     BOOLEAN          NOT NULL DEFAULT FALSE,
        anomaly_reason TEXT,
        object_key     TEXT
    )""",
    """CREATE INDEX IF NOT EXISTS idx_measurements_sensor_time
       ON measurements (sensor_id, measured_at DESC)""",
]

_RETRYABLE = (pg8000.dbapi.InterfaceError, pg8000.dbapi.OperationalError, OSError)

def _connect():
    kwargs = dict(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        timeout=10,
    )
    if os.environ.get("DB_SSL", "true").lower() == "true":
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        kwargs["ssl_context"] = ctx
    conn = pg8000.dbapi.connect(**kwargs)
    conn.autocommit = True
    return conn

def _reset():
    global _conn
    try:
        if _conn is not None:
            _conn.close()
    except Exception:
        pass
    _conn = None

def connection():
    global _conn
    if _conn is None:
        _conn = _connect()
    return _conn

def execute(sql, params=(), fetch=False):
    for attempt in (1, 2):
        try:
            cur = connection().cursor()
            try:
                cur.execute(sql, params)
                return cur.fetchall() if fetch else cur.rowcount
            finally:
                cur.close()
        except _RETRYABLE:
            _reset()
            if attempt == 2:
                raise
            logger.warning("db connection lost, reconnecting")

def ensure_schema():
    global _schema_ready
    if _schema_ready:
        return
    execute("SELECT pg_advisory_lock(727001)")
    try:
        for stmt in SCHEMA_STATEMENTS:
            execute(stmt)
    finally:
        execute("SELECT pg_advisory_unlock(727001)")
    _schema_ready = True

def previous_value(sensor_id, measured_at):
    rows = execute(
        "SELECT value FROM measurements WHERE sensor_id = %s AND measured_at < %s "
        "ORDER BY measured_at DESC LIMIT 1",
        (sensor_id, measured_at), fetch=True)
    return rows[0][0] if rows else None

def insert_measurement(m: dict) -> bool:
    n = execute(
        """INSERT INTO measurements
           (message_id, sensor_id, sensor_type, value, unit, raw_value, raw_unit, lat, lon,
            measured_at, received_at, delta, is_anomaly, anomaly_reason, object_key)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (message_id) DO NOTHING""",
        (m["message_id"], m["sensor_id"], m["sensor_type"], m["value"], m["unit"],
         m["raw_value"], m["raw_unit"], m["lat"], m["lon"], m["measured_at"],
         m["received_at"], m["delta"], m["is_anomaly"], m["anomaly_reason"], m.get("object_key")))
    return n == 1

def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

def history(sensor_id, frm, to, limit):
    sql = ("SELECT message_id, sensor_id, sensor_type, value, unit, raw_value, raw_unit, lat, lon, "
           "measured_at, received_at, delta, is_anomaly, anomaly_reason, object_key "
           "FROM measurements WHERE sensor_id = %s")
    params = [sensor_id]
    if frm:
        sql += " AND measured_at >= %s"
        params.append(frm)
    if to:
        sql += " AND measured_at <= %s"
        params.append(to)
    sql += " ORDER BY measured_at DESC LIMIT %s"
    params.append(limit)
    out = []
    for r in execute(sql, params, fetch=True):
        row = {
            "message_id": str(r[0]), "sensor_id": r[1], "sensor_type": r[2],
            "value": r[3], "unit": r[4], "raw_value": r[5], "raw_unit": r[6],
            "location": {"lat": r[7], "lon": r[8]},
            "measured_at": _iso(r[9]), "received_at": _iso(r[10]),
            "delta": r[11], "is_anomaly": r[12], "anomaly_reason": r[13],
        }
        if r[14]:
            row["object_key"] = r[14]
        out.append(row)
    return out

def stats():
    rows = execute(
        "SELECT sensor_id, sensor_type, count(*), count(*) FILTER (WHERE is_anomaly), "
        "min(measured_at), max(measured_at) FROM measurements GROUP BY sensor_id, sensor_type "
        "ORDER BY sensor_id", fetch=True)
    sensors = [{"sensor_id": r[0], "sensor_type": r[1], "count": r[2], "anomalies": r[3],
                "first_measured_at": _iso(r[4]), "last_measured_at": _iso(r[5])} for r in rows]
    return {"total": sum(x["count"] for x in sensors),
            "anomalies": sum(x["anomalies"] for x in sensors), "sensors": sensors}
