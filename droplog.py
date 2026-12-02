"""Record Windows connection checks and generate a portable incident report."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.parse import urlsplit
import webbrowser

from windows_probes import WindowsProbes


DEFAULT_URL = "https://example.com/"
TEMPLATE = Path(__file__).with_name("index.html")
SAMPLE_MARKER = '<script id="capture" type="application/json">null</script>'


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def write_row(stream, row):
    stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    stream.flush()


def load_capture(path):
    rows = Path(path).read_text(encoding="utf-8").splitlines()
    if not rows:
        raise ValueError("The capture is empty.")
    header = json.loads(rows[0])
    if header.get("schema") != "droplog.v1":
        raise ValueError("The capture has an unsupported format.")
    samples = []
    for index, row in enumerate(rows[1:], 1):
        try:
            samples.append(json.loads(row))
        except json.JSONDecodeError:
            if index != len(rows) - 1:
                raise
    return {"kind": "capture", "meta": header, "samples": samples}


def create_report(path):
    path = Path(path)
    capture = json.dumps(load_capture(path), ensure_ascii=True).replace("<", "\\u003c")
    html = TEMPLATE.read_text(encoding="utf-8")
    if SAMPLE_MARKER not in html:
        raise ValueError("The report template is missing its capture field.")
    output = path.with_suffix(".html")
    output.write_text(html.replace(
        SAMPLE_MARKER, '<script id="capture" type="application/json">' + capture + "</script>", 1
    ), encoding="utf-8")
    return output


def validated_url(value):
    try:
        parts = urlsplit(value)
        if parts.scheme == "https" and parts.hostname and parts.username is None and parts.password is None:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Enter an HTTPS URL without credentials.")


def record(args):
    probes = WindowsProbes(args.url)
    output = args.output
    if output.suffix.lower() != ".ndjson":
        raise ValueError("Use a .ndjson filename for --output.")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.with_suffix(".html").exists():
        raise ValueError("A report already exists at this path. Choose a new capture filename.")
    with output.open("x", encoding="utf-8") as stream, ThreadPoolExecutor(max_workers=1) as pool:
        start = time.monotonic()
        header = {
            "schema": "droplog.v1",
            "started": utc_now(),
            "interval": args.interval,
            "host": urlsplit(args.url).hostname,
        }
        if args.label:
            header["label"] = args.label
        write_row(stream, header)
        print(f"Recording to {output}. Press Ctrl+C to stop.", flush=True)
        previous = None
        try:
            while True:
                poll_start = time.monotonic()
                https_probe = pool.submit(probes.https)
                wifi, address = probes.wifi()
                gateway = probes.gateway(address)
                https, http_code = https_probe.result()
                sample = {
                    "timestamp": utc_now(), "elapsed": round(time.monotonic() - start, 3),
                    "wifi": wifi, "gateway": gateway, "https": https, "http": http_code,
                }
                write_row(stream, sample)
                current = (wifi, gateway, https)
                if current != previous:
                    print(f"{sample['elapsed']:7.1f}s   Wi-Fi {wifi}   Gateway {gateway}   HTTPS {https}", flush=True)
                    previous = current
                next_poll = poll_start + args.interval
                if args.duration and next_poll >= start + args.duration:
                    break
                time.sleep(max(0, next_poll - time.monotonic()))
        except KeyboardInterrupt:
            print("\nRecording stopped.", flush=True)
    return create_report(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("record", help="Record live checks on Windows")
    capture.add_argument("--output", type=Path, default=Path(
        "captures", datetime.now().strftime("droplog-%Y%m%d-%H%M%S.ndjson")
    ))
    capture.add_argument("--interval", type=int, choices=range(2, 11), default=2, metavar="2–10")
    capture.add_argument("--duration", type=int, default=0, help="Stop after this many seconds")
    capture.add_argument("--url", type=validated_url, default=DEFAULT_URL)
    capture.add_argument("--label", type=str.strip, help="Name this capture in the report")
    capture.add_argument("--open", action="store_true", help="Open the generated report")
    report = commands.add_parser("report", help="Rebuild HTML from a local capture file")
    report.add_argument("capture", type=Path)
    report.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if args.command == "record" and args.duration < 0:
        parser.error("--duration must be zero or greater.")
    try:
        output = record(args) if args.command == "record" else create_report(args.capture)
    except (OSError, ValueError) as error:
        parser.exit(1, f"DropLog: {error}\n")
    print(f"Report: {output.resolve()}")
    if args.open:
        webbrowser.open(output.resolve().as_uri())


if __name__ == "__main__":
    main()
