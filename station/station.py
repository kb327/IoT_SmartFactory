import os
import time
import json
import random
import socket
import paho.mqtt.client as mqtt

STATION_ID = os.getenv("STATION_ID", "stationX")
MQTT_HOST = os.getenv("MQTT_HOST", "mqtt-broker")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))

SENSOR_TOPIC = f"factory/sensor/{STATION_ID}"
CMD_TOPIC = f"factory/cmd/{STATION_ID}"

# RUNNING / STOPPED / BROKEN
current_state = "RUNNING"
failure_reason = None

# Początkowe, stabilne wartości
last_temp = random.uniform(45, 55)      # stabilna temperatura
last_vib = random.uniform(0.05, 0.15)   # lekkie wibracje
last_pitch = random.uniform(1, 4)       # delikatny przechył


def bounded_change(value, min_val, max_val, step):
    """
    Zmiana wartości o niewielki krok ±step.
    Dzięki temu dane wyglądają realistycznie.
    """
    change = random.uniform(-step, step)
    new = value + change
    return max(min(new, max_val), min_val)


def simulate_sensors():
    global current_state, failure_reason
    global last_temp, last_vib, last_pitch

    if current_state == "RUNNING":
        # Temperature now rises slightly faster
        last_temp = bounded_change(last_temp, 35, 75, step=1.2)
        # Vibration can accumulate faster
        last_vib = bounded_change(last_vib, 0.0, 0.7, step=0.06)
        # Pitch varies a bit more strongly
        last_pitch = bounded_change(last_pitch, 0.0, 10, step=0.5)

        # New failure thresholds (more realistic)
        if last_temp > 52:
            current_state = "BROKEN"
            failure_reason = f"Overheat: {last_temp:.1f} °C"
        elif last_vib > 0.25:
            current_state = "BROKEN"
            failure_reason = f"High vibration: {last_vib:.2f}"
        elif last_pitch > 4.5:
            current_state = "BROKEN"
            failure_reason = f"Unstable tilt: {last_pitch:.1f}°"

    return {
        "station_id": STATION_ID,
        "temperature": last_temp if current_state == "RUNNING" else None,
        "vibration": last_vib if current_state == "RUNNING" else None,
        "pitch": last_pitch if current_state == "RUNNING" else None,
        "state": current_state,
        "failure_reason": failure_reason,
    }


def on_connect(client, userdata, flags, rc):
    print(f"{STATION_ID} connected to MQTT:", rc, flush=True)
    client.subscribe(CMD_TOPIC)


def on_message(client, userdata, msg):
    global current_state, failure_reason
    global last_temp, last_vib, last_pitch

    try:
        payload = json.loads(msg.payload.decode())
        cmd = payload.get("cmd", "")

        print(f"{STATION_ID} received CMD:", cmd, flush=True)

        if cmd == "STOP":
            current_state = "STOPPED"
        elif cmd == "REPAIR":
            # Naprawa — reset stanu
            current_state = "RUNNING"
            failure_reason = None

            last_temp = random.uniform(40, 50)
            last_vib = random.uniform(0.05, 0.10)
            last_pitch = random.uniform(1, 3)
            client.publish(SENSOR_TOPIC, json.dumps(simulate_sensors()))

    except Exception as e:
        print(f"{STATION_ID} error in on_message:", e, flush=True)


def mqtt_connect_with_retry(client):
    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT, 60)
            print(f"{STATION_ID} connected to broker", flush=True)
            return
        except (ConnectionRefusedError, OSError, socket.error):
            print(f"{STATION_ID} waiting for broker...", flush=True)
            time.sleep(1)


client = mqtt.Client(client_id=STATION_ID)
client.on_connect = on_connect
client.on_message = on_message

mqtt_connect_with_retry(client)
client.loop_start()

# Główna pętla wysyłająca dane
while True:
    if current_state == "RUNNING":
        data = simulate_sensors()
    else:
        data = {
            "station_id": STATION_ID,
            "temperature": None,
            "vibration": None,
            "pitch": None,
            "state": current_state,
            "failure_reason": failure_reason,
        }

    print(STATION_ID, "→ SENSOR:", data, flush=True)
    client.publish(SENSOR_TOPIC, json.dumps(data))
    time.sleep(1)
