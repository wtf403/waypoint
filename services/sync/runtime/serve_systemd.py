"""Production entrypoint retaining the existing systemd credential boundary."""
import os
import sys
import uvicorn
from server import build
from systemd_credentials import app_token
from reminders_socket import configured_scope
from learning_startup import configured_learning_path, LearningStartupError

if __name__ == '__main__':
    selected_scope=configured_scope()
    try:learning_path=configured_learning_path()
    except LearningStartupError:
        # Reject the optional mount but preserve the existing dashboard. No path,
        # policy detail or account data is written to service logs.
        print("Waypoint Learning read-only startup unavailable; disabled.",file=sys.stderr)
        learning_path=None
    app = build(app_token('life-os').encode('ascii'),
                progress_path='/var/lib/waypoint-progress/progress.sqlite',
                progress_zone=os.environ.get('WAYPOINT_TIMEZONE', 'UTC'),
                learning_path=learning_path,
                authorized_reminders_socket=selected_scope is not None,
                selected_reminders_scope=selected_scope)
    uvicorn.run(app, host='127.0.0.1', port=31121, proxy_headers=False,
                access_log=False, log_level='critical')
