# DropLog

DropLog is a Windows recorder for the connection interruptions that disappear before you can investigate them. It samples the Wi-Fi adapter, its IPv4 gateway and an HTTPS endpoint, writes a local log, and builds a standalone incident report.

[Try the interactive sample](https://droplog-krrish.tinyaloes.chatgpt.site) · [Watch the demo](demo.mp4)

The interactive sample replays two simulated incidents. At 12 seconds, the Wi-Fi adapter goes down and the gateway check is skipped. At 36 seconds, the HTTPS check fails while Wi-Fi and gateway checks still pass. Select either incident to see the three check counts and jump to the first failing sample. The support summary includes capture timestamps, the observed check counts and recovery.

## Record on Windows

Requires Python 3.10+ and the Windows system copy of curl. No Python packages or administrator access are needed for a standard Windows user session.

```powershell
py droplog.py record --open
```

Press **Ctrl+C** to stop. DropLog places the NDJSON capture and HTML report in `captures/`. For a short check, use `py droplog.py record --duration 20 --open`. The interval defaults to 2 seconds and can be set with `--interval`. Use `--url https://example.com/` to select an HTTPS endpoint.

You can also choose **Open capture** in the interactive report and select an existing `.ndjson` file. The browser reads it locally. Use **Copy summary** or **Download text** to share the report's findings.

To rebuild a standalone HTML report from the command line, run the report command.

```powershell
py droplog.py report captures/droplog-YYYYMMDD-HHMMSS.ndjson --open
```

## How it works

| Check | What it measures |
| --- | --- |
| Wi-Fi adapter | Windows adapter state. If the adapter can't be identified, the report shows unavailable. |
| Gateway ping | One IPv4 ICMP echo to the gateway of a connected Wi-Fi adapter. Skipped if there is no IPv4 gateway. |
| HTTPS endpoint | Whether the endpoint returned an HTTP response, including 4xx and 5xx. It uses the laptop's active route, which can be Ethernet or a VPN. |

Each sample goes to disk immediately. The report groups consecutive failing samples into one incident, even when different checks fail within it. It estimates the duration from the first failed sample to the next sample where every check that failed has passed. Long sampling gaps break incidents. If the capture ends or a previously failing check becomes unavailable, the report shows that recovery was unobserved. A router can ignore ping, and an endpoint can fail independently.

Capture files store time, the endpoint hostname, check results and HTTP status codes. Wi-Fi network names, device identifiers, gateway addresses and response bodies are excluded. The browser report runs from its local file and has no telemetry.

Windows implementation references: [GetAdaptersAddresses](https://learn.microsoft.com/windows/win32/api/iphlpapi/nf-iphlpapi-getadaptersaddresses), [IcmpSendEcho](https://learn.microsoft.com/windows/win32/api/icmpapi/nf-icmpapi-icmpsendecho).

## Development

Run `py -m unittest` for the recorder tests and `node --test test_report.cjs` for the report tests. Open `index.html` in a browser to work with the built-in trace.
