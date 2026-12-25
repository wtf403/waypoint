"""Production entrypoint retaining the existing systemd credential boundary."""
import os
import uvicorn
from server import build
from systemd_credentials import app_token

if __name__ == '__main__':
    app = build(app_token('life-os').encode('ascii'),
                progress_path='/var/lib/waypoint-progress/progress.sqlite',
                progress_zone=os.environ.get('WAYPOINT_TIMEZONE', 'UTC'))
    uvicorn.run(app, host='127.0.0.1', port=31121, proxy_headers=False,
                access_log=False, log_level='critical')
