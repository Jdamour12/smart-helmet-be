"""
database.py — MySQL Database Layer
=====================================
This module handles all database operations for the Smart Helmet
backend. It creates the schema, manages connections, and provides
functions to insert and query sensor data.

Database Schema (3 tables):
1. sensor_readings  — Every sensor packet stored as a row
2. alerts           — Alert events (gas, fall, temp, helmet)
3. miners           — Registered miners and their helmet assignments

Why MySQL:
- Reliable and widely used in production systems
- Handles concurrent writes from multiple helmets
- Good for time-series queries (dashboard history)
- Your proposal specifies MySQL as a tool (Section 3.2.2)

Connection Setup:
- You need MySQL running on your PC
- We create a database called 'smart_helmet_db'
- Default credentials: root / (your password)

Authors: Jean D Amour KUBWIMANA, Jean de Dieu NIYONKURU
University of Rwanda — Final Year Project 2026
"""

import mysql.connector
from mysql.connector import Error
from datetime import datetime
import os

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


if load_dotenv:
    # Load environment variables from backend/.env when present.
    load_dotenv(
        dotenv_path=os.path.join(os.path.dirname(__file__), ".env"), override=False
    )


# ════════════════════════════════════════════════════════════
#  DATABASE CONFIGURATION
#  Change these to match your MySQL setup
# ════════════════════════════════════════════════════════════

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", 3306)),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD"),
    "database": os.environ.get("DB_NAME", "smart_helmet_db"),
}


class DatabaseManager:
    """
    Manages all database operations for the Smart Helmet system.

    Usage:
        db = DatabaseManager()
        db.initialize()  # Creates database and tables
        db.insert_reading(packet_dict)
        readings = db.get_latest_readings(helmet_id=1)
        db.close()
    """

    def __init__(self, config: dict = None):
        self.config = config or DB_CONFIG
        self.connection = None

    def connect(self):
        """Establish connection to MySQL server."""
        try:
            # First connect without database to create it if needed
            conn_config = {k: v for k, v in self.config.items() if k != "database"}
            self.connection = mysql.connector.connect(**conn_config)
            print(
                f"[DB] Connected to MySQL at {self.config['host']}:{self.config['port']}"
            )
        except Error as e:
            print(f"[DB ERROR] Could not connect to MySQL: {e}")
            print(f"[DB] Make sure MySQL is running and credentials are correct.")
            print(
                f"[DB] Current config: host={self.config['host']}, "
                f"user={self.config['user']}"
            )
            raise

    def initialize(self):
        """
        Create database and all tables if they don't exist.
        Safe to call multiple times — uses IF NOT EXISTS.
        """
        self.connect()
        cursor = self.connection.cursor()

        # Create database
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{self.config['database']}`")
        cursor.execute(f"USE `{self.config['database']}`")
        print(f"[DB] Using database: {self.config['database']}")

        # ── Table 1: sensor_readings ────────────────────────────
        # Stores every sensor packet as a row.
        # This is the main data table — one row per reading per helmet.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                helmet_id       INT NOT NULL,
                timestamp       DATETIME NOT NULL,
                received_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
                
                -- Environmental sensors
                co_ppm          FLOAT,
                ch4_pct         FLOAT,
                temperature_c   FLOAT,
                humidity_pct    FLOAT,
                
                -- Motion sensors (IMU)
                accel_x         FLOAT,
                accel_y         FLOAT,
                accel_z         FLOAT,
                gyro_x          FLOAT,
                gyro_y          FLOAT,
                gyro_z          FLOAT,
                
                -- Safety
                helmet_worn     BOOLEAN,
                
                -- Localization
                step_count      INT,
                heading_deg     FLOAT,
                nearest_gateway_id INT,
                rssi            INT,
                est_x           FLOAT,
                est_y           FLOAT,
                est_zone        VARCHAR(100),
                
                -- Alert flags
                alert_gas       BOOLEAN DEFAULT FALSE,
                alert_temp      BOOLEAN DEFAULT FALSE,
                alert_fall      BOOLEAN DEFAULT FALSE,
                alert_helmet    BOOLEAN DEFAULT FALSE,
                alert_vibration BOOLEAN DEFAULT FALSE,
                
                -- LoRa metadata (from gateway)
                gateway_id      INT,
                gateway_rssi    FLOAT,
                gateway_snr     FLOAT,
                latency_ms      FLOAT,
                
                -- Indexes for fast queries
                INDEX idx_helmet_time (helmet_id, timestamp),
                INDEX idx_timestamp (timestamp),
                INDEX idx_alerts (alert_gas, alert_temp, alert_fall, alert_helmet)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        print("[DB] Table 'sensor_readings' ready")

        # ── Table 2: alerts ─────────────────────────────────────
        # Stores alert events with start/end times and severity.
        # This powers the alert panel on the dashboard.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                helmet_id       INT NOT NULL,
                alert_type      ENUM('gas', 'temperature', 'fall', 
                                     'helmet', 'vibration') NOT NULL,
                severity        ENUM('warning', 'critical') NOT NULL,
                started_at      DATETIME NOT NULL,
                ended_at        DATETIME DEFAULT NULL,
                is_active       BOOLEAN DEFAULT TRUE,
                
                -- Context: what triggered the alert
                trigger_value   VARCHAR(100),
                description     VARCHAR(255),
                zone            VARCHAR(100),
                
                -- Resolution
                acknowledged     BOOLEAN DEFAULT FALSE,
                acknowledged_by  VARCHAR(100) DEFAULT NULL,
                acknowledged_at  DATETIME DEFAULT NULL,
                
                INDEX idx_active (is_active, helmet_id),
                INDEX idx_type (alert_type, started_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        print("[DB] Table 'alerts' ready")

        # ── Table 3: miners ─────────────────────────────────────
        # Registry of miners and their assigned helmets.
        # The dashboard shows miner names, not just helmet IDs.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS miners (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                helmet_id       INT UNIQUE NOT NULL,
                first_name      VARCHAR(50) NOT NULL,
                last_name       VARCHAR(50) NOT NULL,
                role            VARCHAR(50) DEFAULT 'Miner',
                shift           ENUM('morning', 'afternoon', 'night') DEFAULT 'morning',
                is_active       BOOLEAN DEFAULT TRUE,
                registered_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
                
                INDEX idx_helmet (helmet_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        print("[DB] Table 'miners' ready")

        # Insert sample miners if table is empty
        cursor.execute("SELECT COUNT(*) FROM miners")
        if cursor.fetchone()[0] == 0:
            sample_miners = [
                (1, "Jean", "Mugabo", "Miner", "morning"),
                (2, "Eric", "Habimana", "Miner", "morning"),
                (3, "Patrick", "Uwimana", "Shift Lead", "morning"),
                (4, "Claude", "Niyonzima", "Miner", "afternoon"),
            ]
            cursor.executemany(
                "INSERT INTO miners (helmet_id, first_name, last_name, role, shift) "
                "VALUES (%s, %s, %s, %s, %s)",
                sample_miners,
            )
            print(f"[DB] Inserted {len(sample_miners)} sample miners")

        self.connection.commit()
        cursor.close()

        # Reconnect with database selected
        self.connection.close()
        self.connection = mysql.connector.connect(**self.config)
        print("[DB] Database initialization complete!\n")

    # ════════════════════════════════════════════════════════════
    #  INSERT OPERATIONS
    # ════════════════════════════════════════════════════════════

    def insert_reading(self, data: dict) -> int:
        """
        Insert one sensor reading into the database.

        Args:
            data: Dictionary matching the SensorPacket format
                  (from data_models.py or gateway packet)

        Returns:
            The ID of the inserted row
        """
        cursor = self.connection.cursor()

        # Handle nested gateway data (if packet came through gateway)
        sensor = data.get("sensor_data", data)
        gateway_id = data.get("gateway_id", None)
        gateway_rssi = data.get("rssi_dbm", None)
        gateway_snr = data.get("snr_db", None)
        latency_ms = data.get("latency_ms", None)

        # Parse timestamp
        ts = sensor.get("timestamp", datetime.now().isoformat())
        if isinstance(ts, (int, float)):
            # Millis from ESP32 — convert to datetime
            ts = datetime.now().isoformat()

        sql = """
            INSERT INTO sensor_readings (
                helmet_id, timestamp, co_ppm, ch4_pct, 
                temperature_c, humidity_pct,
                accel_x, accel_y, accel_z,
                gyro_x, gyro_y, gyro_z,
                helmet_worn, step_count, heading_deg,
                nearest_gateway_id, rssi, est_x, est_y, est_zone,
                alert_gas, alert_temp, alert_fall, alert_helmet,
                gateway_id, gateway_rssi, gateway_snr, latency_ms
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s
            )
        """
        values = (
            sensor.get("helmet_id", 0),
            ts,
            sensor.get("co_ppm", 0),
            sensor.get("ch4_pct", 0),
            sensor.get("temperature_c", 0),
            sensor.get("humidity_pct", 0),
            sensor.get("accel_x", 0),
            sensor.get("accel_y", 0),
            sensor.get("accel_z", 0),
            sensor.get("gyro_x", 0),
            sensor.get("gyro_y", 0),
            sensor.get("gyro_z", 0),
            sensor.get("helmet_worn", True),
            sensor.get("step_count", 0),
            sensor.get("heading_deg", 0),
            sensor.get("nearest_gateway_id", 0),
            sensor.get("rssi", -50),
            sensor.get("est_x", 0),
            sensor.get("est_y", 0),
            sensor.get("est_zone", "Unknown"),
            sensor.get("alert_gas", False),
            sensor.get("alert_temp", False),
            sensor.get("alert_fall", False),
            sensor.get("alert_helmet", False),
            gateway_id,
            gateway_rssi,
            gateway_snr,
            latency_ms,
        )

        cursor.execute(sql, values)
        self.connection.commit()
        row_id = cursor.lastrowid
        cursor.close()

        # Check if any alerts need to be created
        self._check_and_create_alert(sensor)

        return row_id

    def insert_bulk_readings(self, data_list: list) -> int:
        """Insert multiple readings at once (for loading simulation data)."""
        count = 0
        for data in data_list:
            self.insert_reading(data)
            count += 1
        return count

    def _check_and_create_alert(self, sensor: dict):
        """
        Check if sensor data triggers a new alert or resolves an existing one.

        Alert logic:
        - If alert flag is True and no active alert exists → CREATE new alert
        - If alert flag is False and active alert exists → RESOLVE it (set ended_at)
        """
        cursor = self.connection.cursor(dictionary=True)
        helmet_id = sensor.get("helmet_id", 0)

        alert_checks = [
            (
                "gas",
                sensor.get("alert_gas", False),
                "critical"
                if sensor.get("co_ppm", 0) > 200 or sensor.get("ch4_pct", 0) > 4
                else "warning",
                f"CO:{sensor.get('co_ppm', 0)}ppm CH4:{sensor.get('ch4_pct', 0)}%",
            ),
            (
                "temperature",
                sensor.get("alert_temp", False),
                "critical" if sensor.get("temperature_c", 0) > 50 else "warning",
                f"Temp:{sensor.get('temperature_c', 0)}°C",
            ),
            (
                "fall",
                sensor.get("alert_fall", False),
                "critical",
                "Fall detected by IMU",
            ),
            ("helmet", sensor.get("alert_helmet", False), "warning", "Helmet removed"),
        ]

        for alert_type, is_triggered, severity, trigger_value in alert_checks:
            # Check for existing active alert of this type
            cursor.execute(
                "SELECT id FROM alerts WHERE helmet_id = %s AND alert_type = %s "
                "AND is_active = TRUE",
                (helmet_id, alert_type),
            )
            existing = cursor.fetchone()

            if is_triggered and not existing:
                # Create new alert
                cursor.execute(
                    "INSERT INTO alerts (helmet_id, alert_type, severity, "
                    "started_at, trigger_value, zone, description) "
                    "VALUES (%s, %s, %s, NOW(), %s, %s, %s)",
                    (
                        helmet_id,
                        alert_type,
                        severity,
                        trigger_value,
                        sensor.get("est_zone", "Unknown"),
                        f"{alert_type.upper()} alert for helmet {helmet_id}",
                    ),
                )
            elif not is_triggered and existing:
                # Resolve existing alert
                cursor.execute(
                    "UPDATE alerts SET is_active = FALSE, ended_at = NOW() "
                    "WHERE id = %s",
                    (existing["id"],),
                )

        self.connection.commit()
        cursor.close()

    # ════════════════════════════════════════════════════════════
    #  QUERY OPERATIONS (used by the API endpoints)
    # ════════════════════════════════════════════════════════════

    def get_latest_readings(self, helmet_id: int = None, limit: int = 10) -> list:
        """Get the most recent sensor readings."""
        cursor = self.connection.cursor(dictionary=True)
        if helmet_id:
            cursor.execute(
                "SELECT * FROM sensor_readings WHERE helmet_id = %s "
                "ORDER BY timestamp DESC LIMIT %s",
                (helmet_id, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM sensor_readings ORDER BY timestamp DESC LIMIT %s",
                (limit,),
            )
        results = cursor.fetchall()
        cursor.close()
        # Convert datetime objects to strings for JSON serialization
        for row in results:
            for key, val in row.items():
                if isinstance(val, datetime):
                    row[key] = val.isoformat()
        return results

    def get_current_status(self) -> list:
        """
        Get the latest reading for EACH helmet.
        This powers the dashboard's main view: one card per miner.
        """
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT sr.*, m.first_name, m.last_name, m.role
            FROM sensor_readings sr
            INNER JOIN (
                SELECT helmet_id, MAX(timestamp) as max_ts
                FROM sensor_readings
                GROUP BY helmet_id
            ) latest ON sr.helmet_id = latest.helmet_id 
                    AND sr.timestamp = latest.max_ts
            LEFT JOIN miners m ON sr.helmet_id = m.helmet_id
            ORDER BY sr.helmet_id
        """)
        results = cursor.fetchall()
        cursor.close()
        for row in results:
            for key, val in row.items():
                if isinstance(val, datetime):
                    row[key] = val.isoformat()
        return results

    def get_active_alerts(self) -> list:
        """Get all currently active alerts across all helmets."""
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT a.*, m.first_name, m.last_name
            FROM alerts a
            LEFT JOIN miners m ON a.helmet_id = m.helmet_id
            WHERE a.is_active = TRUE
            ORDER BY a.started_at DESC
        """)
        results = cursor.fetchall()
        cursor.close()
        for row in results:
            for key, val in row.items():
                if isinstance(val, datetime):
                    row[key] = val.isoformat()
        return results

    def get_alert_history(self, limit: int = 50) -> list:
        """Get recent alert history (both active and resolved)."""
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT a.*, m.first_name, m.last_name
            FROM alerts a
            LEFT JOIN miners m ON a.helmet_id = m.helmet_id
            ORDER BY a.started_at DESC
            LIMIT %s
        """,
            (limit,),
        )
        results = cursor.fetchall()
        cursor.close()
        for row in results:
            for key, val in row.items():
                if isinstance(val, datetime):
                    row[key] = val.isoformat()
        return results

    def get_readings_range(
        self, helmet_id: int, start_time: str, end_time: str
    ) -> list:
        """Get readings for a specific helmet within a time range."""
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM sensor_readings WHERE helmet_id = %s "
            "AND timestamp BETWEEN %s AND %s ORDER BY timestamp",
            (helmet_id, start_time, end_time),
        )
        results = cursor.fetchall()
        cursor.close()
        for row in results:
            for key, val in row.items():
                if isinstance(val, datetime):
                    row[key] = val.isoformat()
        return results

    def get_miners(self) -> list:
        """Get all registered miners."""
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM miners WHERE is_active = TRUE")
        results = cursor.fetchall()
        cursor.close()
        for row in results:
            for key, val in row.items():
                if isinstance(val, datetime):
                    row[key] = val.isoformat()
        return results

    def get_statistics(self) -> dict:
        """Get overall system statistics for the dashboard."""
        cursor = self.connection.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) as total FROM sensor_readings")
        total_readings = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(DISTINCT helmet_id) as total FROM sensor_readings")
        active_helmets = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) as total FROM alerts WHERE is_active = TRUE")
        active_alerts = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) as total FROM alerts")
        total_alerts = cursor.fetchone()["total"]

        cursor.close()

        return {
            "total_readings": total_readings,
            "active_helmets": active_helmets,
            "active_alerts": active_alerts,
            "total_alerts_ever": total_alerts,
        }

    def acknowledge_alert(self, alert_id: int, acknowledged_by: str) -> bool:
        """Mark an alert as acknowledged by a supervisor."""
        cursor = self.connection.cursor()
        cursor.execute(
            "UPDATE alerts SET acknowledged = TRUE, acknowledged_by = %s, "
            "acknowledged_at = NOW() WHERE id = %s",
            (acknowledged_by, alert_id),
        )
        self.connection.commit()
        affected = cursor.rowcount
        cursor.close()
        return affected > 0

    def close(self):
        """Close the database connection."""
        if self.connection and self.connection.is_connected():
            self.connection.close()
            print("[DB] Connection closed")


if __name__ == "__main__":
    print("=" * 60)
    print("  Database Initialization")
    print("=" * 60)
    print()
    print("  NOTE: Make sure MySQL is running and update DB_CONFIG")
    print("  with your password if needed.")
    print()

    db = DatabaseManager()
    db.initialize()

    # Show what was created
    stats = db.get_statistics()
    miners = db.get_miners()

    print("Database Statistics:")
    print(f"  Total readings:  {stats['total_readings']}")
    print(f"  Active helmets:  {stats['active_helmets']}")
    print(f"  Active alerts:   {stats['active_alerts']}")
    print(f"\nRegistered Miners:")
    for m in miners:
        print(
            f"  Helmet {m['helmet_id']}: {m['first_name']} {m['last_name']} ({m['role']})"
        )

    db.close()
