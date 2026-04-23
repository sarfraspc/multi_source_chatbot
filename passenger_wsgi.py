import os
import sys
import traceback

# Add the project directory to the sys.path
sys.path.insert(0, '/home/sarfras1usr/public_html')

# Set the Django settings module
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

def application(environ, start_response):
    try:
        from django.core.wsgi import get_wsgi_application
        app = get_wsgi_application()
        return app(environ, start_response)
    except Exception:
        # Catch and display errors for easier debugging
        error = traceback.format_exc()
        start_response('500 Internal Server Error', [('Content-Type', 'text/plain')])
        return [error.encode('utf-8')]
