# Lab 08 Proxy Server

This project implements the PPT requirement: a small Python web proxy server that accepts browser `GET` requests, checks a local cache first, fetches the remote HTTP/HTTPS object on a cache miss, returns it to the browser, and stores it locally for later requests.

## Run

```powershell
python proxy_server.py
```

Default address:

```text
http://127.0.0.1:8080/
```

Example browser URLs:

```text
http://127.0.0.1:8080/www.example.com/
http://127.0.0.1:8080/http://www.example.com/index.html
```

The response header `X-Proxy-Cache` shows whether the content came from cache:

```text
X-Proxy-Cache: MISS
X-Proxy-Cache: HIT
```

## Options

```powershell
python proxy_server.py --host 127.0.0.1 --port 8080 --cache-dir cache
```

## Files

- `proxy_server.py`: proxy server implementation.
- `cache/`: generated local cache directory.
- `experiment_report.md`: coursework report in Markdown.

## Notes

- The lab only requires simple `GET` requests. `POST`, `HEAD`, and browser HTTPS `CONNECT` tunnels are not implemented.
- Binary objects are cached and returned as bytes, so images and other resources can be handled.
