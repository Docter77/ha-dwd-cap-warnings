"""Offline test for the CAP source and the actual fork's coordinator."""
import asyncio
from datetime import timedelta
import importlib
from pathlib import Path
import sys
import types
from unittest.mock import Mock

path = Path(__file__).resolve().parents[1] / "custom_components" / "dwd_weather_warnings"


def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    if "." in name:
        parent, child = name.rsplit(".", 1)
        setattr(sys.modules[parent],child,m)
    return m


module("fork_dwd",__path__=[str(path)])
source=importlib.import_module("fork_dwd.cap_source")
sys.modules["dwd_watch"]=sys.modules["fork_dwd.cap_status"]
import test_extra
from test_watch import alert, pack, t, timeout
from fork_dwd.cap_status import Shadow


class HA:
    async def async_add_executor_job(self, f, *args):
        return f(*args)


class Base:
    def __class_getitem__(cls,t):
        return cls

    def __init__(self,hass,logger,config_entry,name,update_interval):
        self.hass=hass
        self.config_entry=config_entry
        self.update_interval=update_interval


class Failed(Exception):
    pass


legacy=Mock()
class LegacyAPI:
    def __new__(cls, region):
        return legacy(region)

module("dwdwfsapi",DwdWeatherWarningsAPI=LegacyAPI)
module("homeassistant")
module("homeassistant.config_entries",ConfigEntry=Base)
module("homeassistant.const",Platform=types.SimpleNamespace(SENSOR='sensor'))
module("homeassistant.core",HomeAssistant=HA)
module("homeassistant.exceptions",ConfigEntryNotReady=Failed)
module("homeassistant.helpers")
module("homeassistant.helpers.update_coordinator",DataUpdateCoordinator=Base,UpdateFailed=Failed,UpdateFailedUnreachable=Failed)
module("homeassistant.util",location=Mock())
module("fork_dwd.exceptions",CoordinatesNotFoundError=ValueError,EntityNotFoundError=ValueError)
module("fork_dwd.util",get_position_data=Mock())
coord=importlib.import_module("fork_dwd.coordinator")


async def test():
    entry=types.SimpleNamespace(data={"region_identifier":"899999991"})
    c=coord.DwdWeatherWarningsCoordinator(HA(),entry)
    await c._async_setup()
    assert not legacy.called and isinstance(c.api,source.CapSource)
    doc=alert().replace("<severity>",'<eventCode><valueName>II</valueName><value>51</value></eventCode><eventCode><valueName>AREA_COLOR</valueName><value>255 235 59</value></eventCode><severity>')
    reader=Shadow({"899999991":"899999991"})
    payload=pack(doc,alert('future',3))
    c.api.poll=lambda:reader.poll(lambda:(t,payload),t)
    await c._async_update_data()
    item=c.api.current_warnings[0]
    assert item['event_code']==51 and item['color']=='#ffeb3b'
    assert item['start_time']<t<item['end_time']
    assert len(c.api.expected_warnings)==1 and c.api.data_valid
    c.api.poll=lambda:reader.poll(timeout,t)
    try:
        await c._async_update_data()
        raise AssertionError("timeout was accepted")
    except Failed:
        assert not c.api.data_valid and c.api.current_warnings==[item]
        assert c.update_interval==timedelta(seconds=60)
    c.api.poll=lambda:reader.poll(lambda:(t+timedelta(minutes=1),pack()),t+timedelta(minutes=1))
    await c._async_update_data()
    assert c.api.data_valid and not c.api.current_warnings and not c.api.expected_warnings
    assert c.update_interval==timedelta(seconds=300)
    other=coord.DwdWeatherWarningsCoordinator(HA(),types.SimpleNamespace(data={"region_identifier":"199999992"}))
    await other._async_setup()
    legacy.assert_called_once_with("199999992")
    await other._async_update_data()
    legacy.return_value.update.assert_called_once()


asyncio.run(test())
print("PASS: fixed station, metadata, offline, recovery, WFS outside scope")
