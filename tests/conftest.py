import os
import time

# Some tests need to know which day a UTC time falls on.
os.environ["TZ"] = "UTC"
time.tzset()
