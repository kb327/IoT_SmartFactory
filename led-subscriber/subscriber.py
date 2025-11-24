import os
import json
import time
import socket
import paho.mqtt.client as mqtt

MQTT_HOST = os.getenv("MQTT_HOST", "mqtt-broker")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))

CMD_TOPIC = "factory/cmd/+"
SENSOR_TOPIC = "factory/sensor/+"

last_state = {}  # station_id -> state


def log(msg: str):
    print(f"[ALERT] {msg}")


def on_connect(client, userdata, flags, rc):
    print("LED subscriber connected to MQTT:", rc)
    client.subscribe(CMD_TOPIC)
    client.subscribe(SENSOR_TOPIC)


def on_message(client, userdata, msg):
    topic = msg.topic
    try:
        payload = json.loads(msg.payload.decode())
    except Exception:
        print("Bad payload:", msg.payload)
        return

    # komendy z managera (STOP / REPAIR)
    if topic.startswith("factory/cmd/"):
        station = topic.split("/")[-1]
        cmd = payload.get("cmd", "")
        print(f"[CMD] {station}: {cmd}")

    # sensory – wykrywanie zmian stanu RUNNING/STOPPED/BROKEN
    elif topic.startswith("factory/sensor/"):
        station = payload.get("station_id", "unknown")
        state = payload.get("state", "UNKNOWN")
        reason = payload.get("failure_reason")

        prev = last_state.get(station)
        if prev != state:
            last_state[station] = state
            if state == "BROKEN":
                log(f"{station} → BROKEN. Reason: {reason}")
            elif state == "STOPPED":
                log(f"{station} → STOPPED (no data, machine halted).")
            elif state == "RUNNING":
                log(f"{station} → RUNNING (machine operational).")


def mqtt_connect_with_retry(client):
    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT, 60)
            print("LED subscriber connected to broker")
            return
        except (ConnectionRefusedError, OSError, socket.error):
            print("LED subscriber waiting for broker...")
            time.sleep(1)


client = mqtt.Client(client_id="led-subscriber")
client.on_connect = on_connect
client.on_message = on_message

mqtt_connect_with_retry(client)
client.loop_forever()
