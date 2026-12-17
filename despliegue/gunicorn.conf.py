"""Infraestructura de publicación; la aplicación WSGI utiliza Python estándar."""
bind = 'unix:/run/el-zotano/aplicacion.sock'
preload_app = True
workers = 2
worker_class = 'gthread'
threads = 4
timeout = 30
graceful_timeout = 30
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
limit_request_line = 4096
limit_request_fields = 50
limit_request_field_size = 8190
umask = 0o007
forwarded_allow_ips = '127.0.0.1'
secure_scheme_headers = {'X-FORWARDED-PROTO': 'https'}
accesslog = '-'
errorlog = '-'
access_log_format = '%(h)s %(m)s %(U)s %(s)s %(L)s'

