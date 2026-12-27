"""Exercise unmodified HA sensor code with stub platform services. No network."""
from contextlib import redirect_stdout
import io
import json
with redirect_stdout(io.StringIO()):
    from test_cap import module, source, importlib, types, alert, pack, t, timeout
import homeassistant.helpers.update_coordinator as coordinator


class Entity:
    def __init__(self, value):
        self.coordinator=value

    def __class_getitem__(cls, t):
        return cls


module("homeassistant.components")
module("homeassistant.components.sensor",SensorEntity=type("SensorEntity",(),{}), SensorEntityDescription=types.SimpleNamespace)
module("homeassistant.helpers.device_registry",DeviceEntryType=types.SimpleNamespace(SERVICE="service"),DeviceInfo=types.SimpleNamespace)
module("homeassistant.helpers.entity_platform",AddConfigEntryEntitiesCallback=object)
module("homeassistant.util.dt",utcnow=lambda:t)
coordinator.CoordinatorEntity=Entity
sensor=importlib.import_module("fork_dwd.sensor")
api=source.CapSource("899999991")
rows=[sensor.DwdWeatherWarningsSensor(types.SimpleNamespace(api=api),desc,"fixed") for desc in sensor.SENSOR_TYPES]
assert [r._attr_unique_id for r in rows]==["fixed-current_warning_level","fixed-advance_warning_level"]
api.apply(api.poll(lambda:(t,pack(alert(),alert("future",3))),t))
assert all(r.available and r.native_value==2 for r in rows)


def encode():
    return [{"state":str(r.native_value) if r.available else "unavailable",
             "attributes":r.extra_state_attributes} for r in rows]


good=encode()
api.apply(api.poll(timeout,t))
bad=encode()
assert not any(r.available for r in rows)
print(json.dumps([good,bad],default=lambda d:d.isoformat()))
