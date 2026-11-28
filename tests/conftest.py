"""Hace importable el paquete ``gleemd`` desde la raíz del repo al ejecutar pytest."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
