"""Local, read-only research desk; creates an isolated viewer database."""
from pathlib import Path
from http.server import ThreadingHTTPServer
import shutil
import uuid
from urllib.parse import urlparse


def main():
    from .server import App, handler
    from .research_team import team_document
    from .orderflow_service import WorkspaceRepository
    root = Path(__file__).resolve().parents[1]
    isolated = root/'reports'/('team-viewer-'+uuid.uuid4().hex)
    isolated.mkdir(parents=True)
    shutil.copyfile(root/'config.json', isolated/'config.json')
    shutil.copytree(root/'dist', isolated/'dist')
    app = App(isolated)
    app.adaptive_enabled = False
    app.engine.armed = False
    app.connection = 'Read-only research viewer'
    workspace = WorkspaceRepository(root/'reports')

    class Viewer(handler(app)):
        def do_POST(self):
            self.respond(403, {'error': 'Research viewer is read-only'})

        def do_GET(self):
            if not self.valid_host():
                self.respond(403, {'error': 'Local access only'})
                return
            parsed = urlparse(self.path)
            if parsed.path == '/api/research-team' and not parsed.query:
                self.respond(200, team_document(root))
            elif parsed.path == '/api/orderflow-workspace' and not parsed.query:
                self.respond(200, workspace.document())
            else:
                super().do_GET()

    try:
        with ThreadingHTTPServer(('127.0.0.1', 18772), Viewer) as server:
            print('Read-only research desk: http://127.0.0.1:18772/', flush=True)
            server.serve_forever()
    finally:
        app.close()


if __name__ == '__main__':
    main()
