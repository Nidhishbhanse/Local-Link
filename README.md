# Local Link

A local-network file sharing app for laptops, phones and tablets. FastAPI serves a responsive, self-contained web interface. Uploads and downloads preserve the original file bytes.

## Run on Windows

From the project folder in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python start.py
```

Local Link automatically selects the private IPv4 address used by the system's default route. If a VPN or multiple network adapters select the wrong address, run `ipconfig` and use `python start.py --ip 192.168.4.49` with your actual Wi-Fi IPv4 address. Restart the server when changing networks so the URL and QR code update. Allow access through Windows Firewall on trusted private networks only. Open the URL printed by the server on the laptop and iPad, or scan the displayed QR code. Enter the pairing code printed in the terminal on each device. Press Ctrl+C to stop the server.

For a fresh clone, create the environment first with `python -m venv .venv`.

## Features

- File discovery and metadata from the automatically created `shared/` folder
- Direct downloads and uploads from paired devices
- Tracked downloads up to 100 MiB with transfer speed, byte count and ETA, followed by an explicit Save file action
- Direct browser downloads remain available, including for larger files
- Multiple-file selection, drag-and-drop, and per-file upload progress with estimated transferred bytes, speed and time remaining
- Upload completion is confirmed only after the server accepts the file
- QR code with the server's LAN address
- Random pairing code, HTTP-only session cookie and disconnect
- SHA-256 on demand to compare file integrity
- Filename validation, no silent replacement, and a 100 MiB upload limit per file

Files in `shared/` are excluded from Git by the existing .gitignore. The server must be left running during transfers. A file upload is staged and published atomically with a hard link, which requires a filesystem that supports hard links (such as NTFS, ext4 or APFS).

## API

| Method | Endpoint | Pairing |
| --- | --- | --- |
| GET | /health | No |
| GET | /connection | No |
| GET | /qr | No |
| GET | /session | No |
| POST | /pair | Pairing code |
| POST | /disconnect | No |
| GET | /files | Yes |
| POST | /upload | Yes |
| GET | /download/{filename} | Yes |
| GET | /checksum/{filename} | Yes |

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest -v test_local_link test_start
```

For the transfer UI regression tests, install Node.js and run:

```powershell
node test_transfer_ui.cjs
node test_download_ui.cjs
```

## Limitations

This is a local-network MVP, not a public Internet service. Use sample data on a trusted private network. HTTP is unencrypted and there is no per-device revocation beyond disconnecting the current browser or restarting the server (which invalidates all sessions). Do not enable router port forwarding. Upload speed and remaining time are estimates based on browser-reported multipart transfer progress. Tracked downloads buffer up to 100 MiB in browser memory. Select Save file after receiving the complete file; actual disk saving is handled by the browser. Direct download bypasses in-app tracking and uses the browser's native download manager, including for files larger than 100 MiB. Only one tracked transfer runs at a time. A newly tracked download replaces the previous unsaved buffer. There is no resumable transfer or automatic device discovery.
