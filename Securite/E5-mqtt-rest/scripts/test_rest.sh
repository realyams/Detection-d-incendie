#!/usr/bin/env bash
# Tests de l'interface REST. Usage : ./test_rest.sh [url] [api_key]
U=${1:-http://localhost:5000}; K=${2:-}
H=(-H "Content-Type: application/json"); [ -n "$K" ] && H+=(-H "X-API-Key: $K")
echo "--- /health";                curl -s $U/health; echo
echo "--- latest";                 curl -s $U/api/v1/capteurs/latest; echo
echo "--- etat";                   curl -s $U/api/v1/etat; echo
echo "--- status ESP32";           curl -s $U/api/v1/status; echo
echo "--- history (3)";            curl -s "$U/api/v1/capteurs/history?limit=3"; echo
echo "--- mute buzzer";            curl -s -X POST $U/api/v1/commande "${H[@]}" -d '{"action":"mute"}'; echo
echo "--- unmute buzzer";          curl -s -X POST $U/api/v1/commande "${H[@]}" -d '{"action":"unmute"}'; echo
