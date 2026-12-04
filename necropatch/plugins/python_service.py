from necropatch.plugins._fastapi import ServiceProvider
from necropatch.plugins.python2 import PROVIDER as PYTHON

PROVIDER = ServiceProvider(PYTHON, "python3.13")
