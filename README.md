# Smart Water Tank Monitor & Auto-Pump (SE461T IoT Capstone)

Tank node (level sensor -> pump FSM -> TinyML-lite prediction) -> MQTT over mutual TLS -> Mosquitto -> bridge -> InfluxDB -> Grafana.
Signed A/B over-the-air model updates with rollback. 20 automated tests + GitHub Actions CI.

## One-time setup (Windows, Command Prompt, inside this folder)
    python -m pip install -r requirements.txt
    python -m pytest -q                      (expect: 20 passed)
    python scripts/make_certs.py             (creates the certs folder)
    docker compose up -d --build             (starts broker, database, dashboard, bridge)

## Run the simulated node
    cd simulator
    python node.py --certs ../certs
Dashboard: http://localhost:3000  (login admin / admin)  ->  Dashboards -> Smart Water Tank

## Demos
    python node.py --certs ../certs --inject dryrun --inject-after 20 --period 0.2     (pump fault)
    python node.py --certs ../certs --inject glitch --period 0.2                        (bad sensor values)
    (from project root)
    python ota/ota_server.py --node node01 --model simulator/model_v2.json --version 2            good update
    python ota/ota_server.py --node node01 --model simulator/model_v2.json --version 3 --tamper   rejected
    python ota/ota_server.py --node node01 --model simulator/model_v2.json --version 4 --bad      rolled back

## Folders
simulator/ node, FSM, model, training | ota/ OTA publisher | bridge/ MQTT->InfluxDB | mosquitto/ broker config + ACL
scripts/ certificate generator | grafana/ provisioned dashboard | firmware/ ESP32 sketch for Wokwi
tests/ pytest | experiments/ regenerates report figures | docs/figures/ report figures
