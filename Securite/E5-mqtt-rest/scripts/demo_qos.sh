#!/usr/bin/env bash
# Demonstration QoS / retained / Last Will pour le rapport (E5)
# Usage : ./demo_qos.sh [hote]      (defaut : localhost)
H=${1:-localhost}; B=m2i2a/08

echo "== 1. QoS 0/1/2 : un abonne QoS 2 recoit chaque niveau au minimum de (QoS pub, QoS abo)"
mosquitto_sub -h $H -t "$B/demo/#" -q 2 -v -W 4 &
sleep 0.5
for q in 0 1 2; do mosquitto_pub -h $H -t "$B/demo/q$q" -q $q -m "message QoS $q"; done
wait

echo; echo "== 2. Retained : le dernier etat est livre a un abonne qui arrive APRES"
mosquitto_pub -h $H -t "$B/demo/etat" -q 1 -r -m '{"etat":1}'
mosquitto_sub -h $H -t "$B/demo/etat" -C 1 -W 2 -v
mosquitto_pub -h $H -t "$B/demo/etat" -r -n        # efface le retained

echo; echo "== 3. Last Will : mort brutale d'un client => broker publie 'offline'"
mosquitto_sub -h $H -t "$B/demo/lwt" -v -W 6 &
sleep 0.5
# client "ESP32" : reste connecte, declare un Last Will
mosquitto_sub -h $H -t "$B/demo/ignore" -i esp32-demo \
  --will-topic "$B/demo/lwt" --will-payload offline --will-qos 1 --will-retain &
PID=$!; sleep 1
mosquitto_pub -h $H -t "$B/demo/lwt" -r -m online
sleep 0.5; kill -9 $PID 2>/dev/null     # coupure brutale, sans DISCONNECT
wait
mosquitto_pub -h $H -t "$B/demo/lwt" -r -n   # nettoyage
