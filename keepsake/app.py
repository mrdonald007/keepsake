"""Start Keepsake: run the local server and open the screen in the browser."""

import os
import sys
import threading
import webbrowser

from . import __version__, server, store


def main():
    store.DATA_DIR.mkdir(parents=True, exist_ok=True)  # Keepsake's own folder, even when no tools need setting up
    port = int(os.environ.get("KEEPSAKE_PORT", "0"))
    httpd = server.make_server(port)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/#{server.TOKEN}"
    print(f"Keepsake {__version__} is running.", flush=True)
    print(f"Your browser should open by itself. If it doesn't, open:\n  {url}\n", flush=True)
    print("Close this window to stop Keepsake.", flush=True)
    if not os.environ.get("KEEPSAKE_NO_BROWSER"):
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
