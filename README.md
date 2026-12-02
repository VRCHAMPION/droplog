# DropLog

DropLog is a Windows recorder for the connection interruptions that disappear before you can investigate them. It takes timed samples of the Wi-Fi adapter, its IPv4 gateway and an HTTPS endpoint. It writes a local log as it runs and builds a standalone report with a timeline, interruption estimates and a copyable summary.

[Try the interactive sample](https://droplog-krrish.tinyaloes.chatgpt.site) · [Watch the demo](demo.mp4)

The sample is simulated and illustrates two different patterns. First the Wi-Fi adapter goes down and the gateway check is skipped. Later Wi-Fi and its gateway still pass while the HTTPS check fails.

## Record on Windows

Requires Python 3.10+ and the Windows system copy of curl. No Python packages or administrator access are needed for a standard Windows user session.

```powershell
py droplog.py record --open
```

Press **Ctrl+C** to stop. DropLog places the NDJSON capture and HTML report in `captures/`. For a short check, use `py droplog.py record --duration 20 --open`. The interval defaults to 2 seconds and can be set with `--interval`. Use `--url https://example.com/` to select an HTTPS endpoint.

Rebuild a report from a saved capture.

```powershell
py droplog.py report captures/droplog-YYYYMMDD-HHMMSS.ndjson --open
```

## How it works

| Check | What it measures |
| --- | --- |
| Wi-Fi adapter | Windows adapter state. If the adapter can't be identified, the report shows unavailable. |
| Gateway ping | One IPv4 ICMP echo to the gateway of a connected Wi-Fi adapter. Skipped if there is no IPv4 gateway. |
| HTTPS endpoint | Whether the endpoint returned an HTTP response, including 4xx and 5xx. It uses the laptop's active route, which can be Ethernet or a VPN. |

Each sample goes to disk immediately. The report estimates interruption lengths from the first failed sample to the next recorded pass and marks long sampling gaps as unavailable. A router can ignore ping, and an endpoint can fail independently. Use the timeline to describe the observed symptoms.

Capture files store time, the endpoint hostname, check results and HTTP status codes. Wi-Fi network names, device identifiers, gateway addresses and response bodies are excluded. The browser report runs from its local file and has no telemetry.

Windows implementation references: [GetAdaptersAddresses](https://learn.microsoft.com/windows/win32/api/iphlpapi/nf-iphlpapi-getadaptersaddresses), [IcmpSendEcho](https://learn.microsoft.com/windows/win32/api/icmpapi/nf-icmpapi-icmpsendecho).

## Development

Run `py -m unittest`. Open `index.html` in a browser to work with the built-in trace.
