from necropatch.plugins._fastapi import ServiceProvider
from necropatch.plugins.php5 import PROVIDER as PHP

PROVIDER = ServiceProvider(PHP, "php")
