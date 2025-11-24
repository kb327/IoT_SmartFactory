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


def simulate_sensors():
    """
    Zwraca słownik z danymi sensorów i ewentualnie ustawia awarię.
    """
    global current_state, failure_reason

    # generujemy tylko te dane, które mają wpływ na zatrzymanie
    temp = random.uniform(30, 90)    # °C
    vib = random.uniform(0, 1.3)     # wibracje
    pitch = random.uniform(0, 25)    # przechył

    # sprawdzamy progi tylko gdy stacja działa
    if current_state == "RUNNING":
        if temp > 80:
            current_state = "BROKEN"
            failure_reason = f"Overheat: {temp:.1f} °C"
        elif vib > 1.0:
            current_state = "BROKEN"
            failure_reason = f"High vibration: {vib:.2f}"
        elif pitch > 20:
            current_state = "BROKEN"
            failure_reason = f"Unstable tilt: {pitch:.1f}°"

    data = {
        "station_id": STATION_ID,
        "temperature": temp if current_state == "RUNNING" else None,
        "vibration": vib if current_state == "RUNNING" else None,
        "pitch": pitch if current_state == "RUNNING" else None,
        "state": current_state,
        "failure_reason": failure_reason,
    }
    return data


def on_connect(client, userdata, flags, rc):
    print(f"{STATION_ID} connected to MQTT:", rc)
    client.subscribe(CMD_TOPIC)


def on_message(client, userdata, msg):
    global current_state, failure_reason

    try:
        payload = json.loads(msg.payload.decode())
        cmd = payload.get("cmd", "")

        print(f"{STATION_ID} received CMD:", cmd)

        if cmd == "STOP":
            current_state = "STOPPED"
        elif cmd == "REPAIR":
            # naprawa: wracamy do RUNNING, czyścimy powód awarii
            current_state = "RUNNING"
            failure_reason = None

    except Exception as e:
        print(f"{STATION_ID} error in on_message:", e)


def mqtt_connect_with_retry(client):
    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT, 60)
            print(f"{STATION_ID} connected to broker")
            return
        except (ConnectionRefusedError, OSError, socket.error):
            print(f"{STATION_ID} waiting for broker...")
            time.sleep(1)


client = mqtt.Client(client_id=STATION_ID)
client.on_connect = on_connect
client.on_message = on_message

mqtt_connect_with_retry(client)
client.loop_start()

# główna pętla wysyłająca dane
while True:
    # jeśli STOPPED lub BROKEN → nie wysyłamy nowych odczytów sensorów
    if current_state == "RUNNING":
        data = simulate_sensors()
        print(STATION_ID, "→ SENSOR:", data)
        client.publish(SENSOR_TOPIC, json.dumps(data))
    else:
        # nie wysyłamy nic – stacja zatrzymana/zepsuta
        pass

    # wolniejsza zmiana danych, żeby było czytelniej na wykresie
    time.sleep(3)
