"""Read-only visual dashboard shell; never starts/stops the forward collector."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
import shutil
import uuid

from .server import App, handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18768)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    isolated = root/'reports'/('forward-viewer-'+uuid.uuid4().hex)
    isolated.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(root/'config.json', isolated/'config.json')
    shutil.copytree(root/'dist', isolated/'dist')
    app = App(isolated)
    app.adaptive_enabled = False
    app.engine.armed = False
    app.engine.source = 'forward_viewer'
    app.connection = 'Read-only viewer'
    app.data_note = 'Forward heatmap reads the separate collector. Other desk panels are separate, empty viewer state.'
    app.forward_reports_root = root/'reports'

    class ReadOnlyHandler(handler(app)):
        def do_POST(self):
            self.respond(403, {'error': 'Forward viewer is read-only; collector runs separately'})

    server = None
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), ReadOnlyHandler)
        print(f'Read-only forward dashboard: http://127.0.0.1:{args.port}', flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if server:
            server.server_close()
        app.close()


if __name__ == '__main__':
    main()
