from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import json
import threading
import time
import socket
import paho.mqtt.client as mqtt
from pathlib import Path
import os
app = FastAPI(title="Smart Factory Manager")

MQTT_HOST = os.getenv("MQTT_HOST", "mqtt-broker")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))

# ostatni stan każdej stacji
factory_data = {}
# historia pomiarów (ostatnie 100)
history = {}

SENSOR_TOPIC = "factory/sensor/+"
CMD_TOPIC = "factory/cmd/"


# ========== MQTT ==========

def on_connect(client, userdata, flags, rc):
    print("Manager connected to MQTT:", rc)
    client.subscribe(SENSOR_TOPIC)


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        station_id = payload.get("station_id")
        if not station_id:
            return

        # zapamiętujemy ostatni stan stacji
        factory_data[station_id] = payload

        # dopisujemy do historii
        if station_id not in history:
            history[station_id] = []
        if payload.get("temperature") is not None:
            history[station_id].append(payload)
            history[station_id] = history[station_id][-100:]

    except Exception as e:
        print("Error parsing sensor msg:", e)


def mqtt_connect_with_retry(client, host, port):
    while True:
        try:
            client.connect(host, port, 60)
            print("Manager connected to broker")
            return
        except (ConnectionRefusedError, OSError, socket.error):
            print("MQTT not ready – manager retry in 1s...")
            time.sleep(1)


def mqtt_loop():
    client = mqtt.Client(client_id="manager")
    client.on_connect = on_connect
    client.on_message = on_message
    mqtt_connect_with_retry(client, MQTT_HOST, MQTT_PORT)
    client.loop_forever()


# startujemy osobny wątek z pętlą MQTT
threading.Thread(target=mqtt_loop, daemon=True).start()


# ========== API ==========

@app.get("/api/stations")
def get_all_stations():
    """
    Zwraca ostatni stan każdej stacji.
    """
    return factory_data


@app.get("/api/history/{station_id}")
def get_station_history(station_id: str):
    """
    Zwraca historię pomiarów danej stacji (ostatnie 100).
    """
    return history.get(station_id, [])


@app.post("/api/cmd/{station_id}/{cmd}")
def send_cmd(station_id: str, cmd: str):
    """
    Wysyła komendę STOP / REPAIR do konkretnej stacji.
    """
    topic = f"{CMD_TOPIC}{station_id}"
    print("Publishing CMD:", topic, cmd)

    client = mqtt.Client()
    mqtt_connect_with_retry(client, MQTT_HOST, MQTT_PORT)
    client.publish(topic, json.dumps({"cmd": cmd}))
    client.disconnect()

    return {"status": "sent", "station": station_id, "cmd": cmd}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    """
    Zwraca stronę HTML dashboardu.
    """
    html = Path(__file__).parent / "dashboard.html"
    return html.read_text()
