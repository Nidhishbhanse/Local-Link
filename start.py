"""Start Local Link on a trusted private network."""
import argparse
import ipaddress
import os

import uvicorn

parser = argparse.ArgumentParser(description="Start Local Link")
parser.add_argument("--ip", required=True, help="Laptop's private Wi-Fi IPv4 address")
parser.add_argument("--port", type=int, default=8000)
args = parser.parse_args()
try:
    address = ipaddress.IPv4Address(args.ip)
except ValueError:
    parser.error("Enter a valid IPv4 address")
if not any(address in ipaddress.IPv4Network(network) for network in
           ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
    parser.error("Enter the laptop's private Wi-Fi IPv4 address")
if not 1 <= args.port <= 65535:
    parser.error("Port must be between 1 and 65535")
os.environ["LOCAL_LINK_IP"] = str(address)
os.environ["LOCAL_LINK_PORT"] = str(args.port)
# Bind only to the Wi-Fi address specified by the owner.
uvicorn.run("main:app", host=str(address), port=args.port)
