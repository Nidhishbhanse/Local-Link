"""Start Local Link on a trusted private network."""
import argparse
import ipaddress
import os
import socket

PRIVATE_NETWORKS = tuple(
    ipaddress.IPv4Network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def private_ipv4(value):
    try:
        address = ipaddress.IPv4Address(value)
    except ValueError:
        raise ValueError("Enter a valid IPv4 address") from None
    if not any(address in network for network in PRIVATE_NETWORKS):
        raise ValueError("Enter a private LAN IPv4 address")
    return str(address)


def detect_lan_ip():
    # UDP connect selects the OS route without sending any application data.
    # The destination is in a documentation-only network.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            address = probe.getsockname()[0]
    except OSError:
        raise ValueError(
            "No active IPv4 route found. Connect to Wi-Fi or use --ip with "
            "your private LAN address."
        ) from None
    try:
        return private_ipv4(address)
    except ValueError:
        raise ValueError(
            "Automatic detection did not find a private LAN address. "
            "Connect to Wi-Fi or specify --ip manually."
        ) from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start Local Link")
    parser.add_argument("--ip", help="Override the automatically detected LAN IPv4 address")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    try:
        address = private_ipv4(args.ip) if args.ip is not None else detect_lan_ip()
    except ValueError as exc:
        parser.error(str(exc))

    # Check that the selected address belongs to this computer.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
            check.bind((address, 0))
    except OSError:
        parser.error(
            f"Cannot bind to {address}. Check your network connection or "
            "run without --ip to detect the current address."
        )

    os.environ["LOCAL_LINK_IP"] = address
    os.environ["LOCAL_LINK_PORT"] = str(args.port)
    print(f"Using LAN address: {address}", flush=True)

    import uvicorn
    # Bind to the selected private interface only, never all interfaces.
    uvicorn.run("main:app", host=address, port=args.port)


if __name__ == "__main__":
    main()
