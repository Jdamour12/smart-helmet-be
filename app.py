"""
app.py — FastAPI Backend Server
==================================
This is the main backend server for the Smart Helmet system.
It provides a REST API that:

1. RECEIVES sensor packets from the LoRa gateway (POST)
2. SERVES data to the dashboard (GET)
3. MANAGES alerts (GET, PUT)
4. PROVIDES system statistics (GET)

API Endpoints:
  POST /api/packets           — Receive a new sensor packet
  GET  /api/packets/latest    — Get latest readings (all helmets)
  GET  /api/packets/{id}      — Get readings for specific helmet
  GET  /api/status            — Get current status of all miners
  GET  /api/alerts            — Get active alerts
  GET  /api/alerts/history    — Get alert history
  PUT  /api/alerts/{id}/ack   — Acknowledge an alert
  GET  /api/miners            — Get registered miners
  GET  /api/stats             — Get system statistics
  GET  /api/health            — Health check endpoint

How to run:
  pip install fastapi uvicorn mysql-connector-python
  python app.py

Then open http://localhost:8000/docs for interactive API documentation.

Authors: Jean D Amour KUBWIMANA, Jean de Dieu NIYONKURU
University of Rwanda — Final Year Project 2026
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import uvicorn
import json

from database import DatabaseManager


# ════════════════════════════════════════════════════════════
#  APP CONFIGURATION
# ════════════════════════════════════════════════════════════

app = FastAPI(
    title="Smart Safety Helmet API",
    description=(
        "Backend API for the AI-Enabled IoT Smart Safety Helmet system. "
        "Receives sensor data from underground miners' helmets via LoRa "
        "gateways and serves real-time monitoring data to the supervisor "
        "dashboard."
    ),
    version="1.0.0",
    contact={
        "name": "Jean D Amour KUBWIMANA & Jean de Dieu NIYONKURU",
        "url": "https://www.ur.ac.rw",
    },
)

# Allow dashboard (running on different port) to access the API
# This is called CORS (Cross-Origin Resource Sharing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # In production, restrict to dashboard URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database connection (initialized on startup)
db: DatabaseManager = None


# ════════════════════════════════════════════════════════════
#  REQUEST/RESPONSE MODELS
#  These define the exact format of API inputs and outputs.
#  FastAPI uses these for validation and documentation.
# ════════════════════════════════════════════════════════════

class SensorPacketInput(BaseModel):
    """
    The data format expected when a gateway sends a packet.
    This matches the GatewayPacket format from Phase 4.
    """
    # Sensor data (can be nested or flat)
    sensor_data: Optional[dict] = None

    # If flat format (direct from simulator)
    helmet_id: Optional[int] = None
    timestamp: Optional[str] = None
    co_ppm: Optional[float] = None
    ch4_pct: Optional[float] = None
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    accel_x: Optional[float] = None
    accel_y: Optional[float] = None
    accel_z: Optional[float] = None
    gyro_x: Optional[float] = None
    gyro_y: Optional[float] = None
    gyro_z: Optional[float] = None
    helmet_worn: Optional[bool] = None
    step_count: Optional[int] = None
    heading_deg: Optional[float] = None
    nearest_gateway_id: Optional[int] = None
    rssi: Optional[int] = None
    est_x: Optional[float] = None
    est_y: Optional[float] = None
    est_zone: Optional[str] = None
    alert_gas: Optional[bool] = None
    alert_temp: Optional[bool] = None
    alert_fall: Optional[bool] = None
    alert_helmet: Optional[bool] = None

    # Gateway metadata
    gateway_id: Optional[int] = None
    rssi_dbm: Optional[float] = None
    snr_db: Optional[float] = None
    latency_ms: Optional[float] = None


class AcknowledgeInput(BaseModel):
    """Input for acknowledging an alert."""
    acknowledged_by: str


class ApiResponse(BaseModel):
    """Standard API response wrapper."""
    success: bool
    message: str
    data: Optional[dict] = None


# ════════════════════════════════════════════════════════════
#  STARTUP / SHUTDOWN EVENTS
# ════════════════════════════════════════════════════════════

@app.on_event("startup")
async def startup():
    """Initialize database connection when server starts."""
    global db
    print("\n" + "=" * 50)
    print("  Smart Safety Helmet — Backend Server")
    print("=" * 50 + "\n")

    db = DatabaseManager()
    try:
        db.initialize()
        print("[SERVER] Database connected and initialized")
    except Exception as e:
        print(f"[SERVER ERROR] Database initialization failed: {e}")
        print("[SERVER] Server will start but database features won't work")
        db = None


@app.on_event("shutdown")
async def shutdown():
    """Close database connection when server stops."""
    global db
    if db:
        db.close()
        print("[SERVER] Database connection closed")


# ════════════════════════════════════════════════════════════
#  API ENDPOINTS
# ════════════════════════════════════════════════════════════

# ── Health Check ────────────────────────────────────────────

@app.get("/api/health", tags=["System"])
async def health_check():
    """
    Check if the server and database are running.
    The dashboard calls this to show connection status.
    """
    db_status = "connected" if db and db.connection and db.connection.is_connected() else "disconnected"
    return {
        "status": "running",
        "database": db_status,
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0",
    }


# ── Receive Packets ─────────────────────────────────────────

@app.post("/api/packets", tags=["Packets"])
async def receive_packet(packet: SensorPacketInput):
    """
    Receive a sensor packet from the LoRa gateway.
    
    This is the main data ingestion endpoint. The gateway sends
    packets here every 2 seconds per helmet. The server stores
    the data and checks for alerts.
    
    Accepts both:
    - Gateway format: { sensor_data: {...}, gateway_id: ..., rssi_dbm: ... }
    - Direct format: { helmet_id: ..., co_ppm: ..., ... }
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        packet_dict = packet.dict(exclude_none=True)
        row_id = db.insert_reading(packet_dict)

        # Determine helmet_id for response
        helmet_id = (
            packet.helmet_id
            or (packet.sensor_data or {}).get("helmet_id", "unknown")
        )

        return {
            "success": True,
            "message": f"Packet stored (id={row_id})",
            "helmet_id": helmet_id,
            "reading_id": row_id,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error storing packet: {str(e)}")


@app.post("/api/packets/bulk", tags=["Packets"])
async def receive_bulk_packets(packets: List[SensorPacketInput]):
    """
    Receive multiple packets at once.
    Used for loading simulation data or batch uploads.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        count = 0
        for packet in packets:
            packet_dict = packet.dict(exclude_none=True)
            db.insert_reading(packet_dict)
            count += 1

        return {
            "success": True,
            "message": f"Stored {count} packets",
            "count": count,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error storing packets: {str(e)}")


# ── Query Packets ───────────────────────────────────────────

@app.get("/api/packets/latest", tags=["Packets"])
async def get_latest_packets(
    helmet_id: Optional[int] = Query(None, description="Filter by helmet ID"),
    limit: int = Query(20, description="Number of readings to return", ge=1, le=500),
):
    """
    Get the most recent sensor readings.
    
    Used by the dashboard to show live data in charts and tables.
    Can filter by helmet_id to show readings from a specific miner.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    readings = db.get_latest_readings(helmet_id=helmet_id, limit=limit)
    return {
        "success": True,
        "count": len(readings),
        "readings": readings,
    }


@app.get("/api/packets/{helmet_id}/range", tags=["Packets"])
async def get_packets_range(
    helmet_id: int,
    start: str = Query(..., description="Start time (ISO format)"),
    end: str = Query(..., description="End time (ISO format)"),
):
    """
    Get readings for a helmet within a specific time range.
    Used for historical analysis and report generation.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    readings = db.get_readings_range(helmet_id, start, end)
    return {
        "success": True,
        "helmet_id": helmet_id,
        "count": len(readings),
        "readings": readings,
    }


# ── Miner Status ────────────────────────────────────────────

@app.get("/api/status", tags=["Status"])
async def get_current_status():
    """
    Get the current status of ALL miners.
    
    Returns the latest reading for each helmet, joined with
    miner information (name, role). This powers the main
    dashboard view: one status card per miner showing their
    current sensor readings and alert state.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    status = db.get_current_status()
    return {
        "success": True,
        "count": len(status),
        "miners": status,
    }


# ── Alerts ──────────────────────────────────────────────────

@app.get("/api/alerts", tags=["Alerts"])
async def get_active_alerts():
    """
    Get all currently active (unresolved) alerts.
    
    These are displayed prominently on the dashboard's alert panel.
    Active alerts mean a miner is currently in a dangerous situation.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    alerts = db.get_active_alerts()
    return {
        "success": True,
        "count": len(alerts),
        "alerts": alerts,
    }


@app.get("/api/alerts/history", tags=["Alerts"])
async def get_alert_history(
    limit: int = Query(50, description="Number of alerts to return", ge=1, le=500),
):
    """
    Get alert history (both active and resolved).
    Used for reports and analysis.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    alerts = db.get_alert_history(limit=limit)
    return {
        "success": True,
        "count": len(alerts),
        "alerts": alerts,
    }


@app.put("/api/alerts/{alert_id}/acknowledge", tags=["Alerts"])
async def acknowledge_alert(alert_id: int, body: AcknowledgeInput):
    """
    Acknowledge an alert (supervisor has seen and is responding).
    
    This doesn't resolve the alert — it just marks that the
    supervisor is aware. The alert resolves automatically when
    the sensor readings return to safe levels.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    success = db.acknowledge_alert(alert_id, body.acknowledged_by)
    if not success:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")

    return {
        "success": True,
        "message": f"Alert {alert_id} acknowledged by {body.acknowledged_by}",
    }


# ── Miners ──────────────────────────────────────────────────

@app.get("/api/miners", tags=["Miners"])
async def get_miners():
    """
    Get all registered miners and their helmet assignments.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    miners = db.get_miners()
    return {
        "success": True,
        "count": len(miners),
        "miners": miners,
    }


# ── Statistics ──────────────────────────────────────────────

@app.get("/api/stats", tags=["System"])
async def get_statistics():
    """
    Get overall system statistics.
    Shown on the dashboard's summary cards.
    """
    if not db:
        raise HTTPException(status_code=503, detail="Database not available")

    stats = db.get_statistics()
    return {
        "success": True,
        "stats": stats,
    }


# ════════════════════════════════════════════════════════════
#  RUN SERVER
# ════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\nStarting Smart Safety Helmet Backend Server...")
    print("API Documentation: http://localhost:8000/docs")
    print("Press Ctrl+C to stop\n")

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,    # Auto-reload when code changes (dev mode)
        log_level="info",
    )
