"""EcoFlow Python SDK."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

from ecoflow.auth import EcoFlowCredentials
from ecoflow.client import EcoFlowClient
from ecoflow.devices import (
    BatteryDevice,
    DiscoveredDevice,
    MicroInverterDevice,
    SmartHomePanelDevice,
    SmartMeterDevice,
    SmartPlugDevice,
    StreamAcProDevice,
    StreamUltraDevice,
    Wave3Device,
)
from ecoflow.endpoints import Endpoints
from ecoflow.exceptions import (
    EcoFlowAuthError,
    EcoFlowConnectionError,
    EcoFlowDataUnavailableError,
    EcoFlowDeviceNotFoundError,
    EcoFlowDeviceOfflineError,
    EcoFlowError,
    EcoFlowTimeoutError,
)
from ecoflow.models import (
    BatteryStatus,
    SmartMeterData,
    SmartPlugData,
    StreamUltraStatus,
    Wave3Mode,
    Wave3Status,
)

# Wave3Connection is an optional import — requires pip install ecoflow-python[wave3]
try:
    from ecoflow.private import Wave3Connection
except ImportError:  # protobuf not installed — Wave3Connection unavailable
    _wave3_available = False
else:
    _wave3_available = True

try:
    # Single source of truth: pyproject.toml [project].version.
    __version__ = _dist_version("ecoflow-python")
except PackageNotFoundError:  # running from a source tree without installing
    __version__ = "0.0.0+unknown"

__all__: list[str] = [
    "EcoFlowClient",
    "EcoFlowCredentials",
    "Endpoints",
    "EcoFlowError",
    "EcoFlowAuthError",
    "EcoFlowConnectionError",
    "EcoFlowDataUnavailableError",
    "EcoFlowDeviceNotFoundError",
    "EcoFlowTimeoutError",
    "EcoFlowDeviceOfflineError",
    "BatteryStatus",
    "SmartPlugData",
    "SmartMeterData",
    "StreamUltraStatus",
    "Wave3Status",
    "Wave3Mode",
    "BatteryDevice",
    "SmartPlugDevice",
    "SmartMeterDevice",
    "MicroInverterDevice",
    "StreamUltraDevice",
    "StreamAcProDevice",
    "Wave3Device",
    "SmartHomePanelDevice",
    "DiscoveredDevice",
]
# Listed only when importable, so `from ecoflow import *` works without the
# wave3 extra.
if _wave3_available:
    __all__ += ["Wave3Connection"]  # requires pip install ecoflow-python[wave3]
