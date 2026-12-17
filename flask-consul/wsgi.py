import atexit
from manager import app
from views import jobs

scheduler = jobs.init()
scheduler.init_app(app)
scheduler.start()

atexit.register(lambda: scheduler.shutdown(wait=False))
