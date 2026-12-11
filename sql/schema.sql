CREATE TABLE IF NOT EXISTS measurements (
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
);

CREATE INDEX IF NOT EXISTS idx_measurements_sensor_time
    ON measurements (sensor_id, measured_at DESC);
