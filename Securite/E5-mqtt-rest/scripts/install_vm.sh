#!/usr/bin/env bash
# Option A : Mosquitto directement sur la VM (Debian/Ubuntu)
set -e
sudo apt update && sudo apt install -y mosquitto mosquitto-clients
sudo cp "$(dirname "$0")/../mosquitto/config/mosquitto.conf" /etc/mosquitto/conf.d/aiot.conf
# sur la VM, retirer les lignes persistence_* et log_dest du fichier copie
# (deja definies dans /etc/mosquitto/mosquitto.conf) pour eviter les doublons
sudo sed -i '/^persistence/d;/^log_dest/d;/^log_type/d;/^connection_messages/d' /etc/mosquitto/conf.d/aiot.conf
sudo systemctl enable --now mosquitto
sudo systemctl restart mosquitto
systemctl --no-pager status mosquitto | head -5
