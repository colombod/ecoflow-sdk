"""Property tests for STREAM SOC selection (lean/EcoflowModel/Soc.lean)."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ecoflow.devices.stream_ultra import StreamUltraDevice
from ecoflow.models.stream_ultra import StreamUltraStatus
from tests.properties._model import soc_select

reading = st.one_of(st.none(), st.just(0), st.integers(min_value=0, max_value=100))


def _payload(bms: int | None, pack: int | None, cms: int | None) -> dict[str, Any]:
    keys = {"bmsBattSoc": bms, "soc": pack, "cmsBattSoc": cms}
    return {k: v for k, v in keys.items() if v is not None}


def _batt_soc(bms: int | None, pack: int | None, cms: int | None) -> float:
    return StreamUltraStatus.from_quota_payload(
        "BK1", _payload(bms, pack, cms)
    ).batt_soc


@given(bms=reading, pack=reading, cms=reading)
def test_soc_matches_model_when_known(
    bms: int | None, pack: int | None, cms: int | None
) -> None:
    """Wherever the desired selection knows the SOC, the SDK reports that value.

    Lean: EcoflowModel.Soc.python_agrees_when_known, select_no_invention, select_range
    """
    desired = soc_select(bms, pack, cms)
    if desired is not None:
        assert _batt_soc(bms, pack, cms) == desired
        assert 0 <= desired <= 100


@given(x=st.integers(min_value=1, max_value=100), pack=reading, cms=reading)
def test_soc_prefers_bms(x: int, pack: int | None, cms: int | None) -> None:
    """Lean: EcoflowModel.Soc.select_prefers_bms"""
    assert _batt_soc(x, pack, cms) == x


@given(
    bms=st.sampled_from([None, 0]),
    x=st.integers(min_value=1, max_value=100),
    cms=reading,
)
def test_cascade_slave_uses_pack(bms: int | None, x: int, cms: int | None) -> None:
    """A cascade slave (cmsBattSoc 0) reports its pack SOC.

    Lean: EcoflowModel.Soc.select_slave_uses_pack
    """
    assert _batt_soc(bms, x, cms) == x


@given(
    bms=st.sampled_from([None, 0]),
    pack=st.sampled_from([None, 0]),
    x=st.integers(min_value=1, max_value=100),
)
def test_cms_is_last_resort(bms: int | None, pack: int | None, x: int) -> None:
    """Lean: EcoflowModel.Soc.select_cms_fallback"""
    assert _batt_soc(bms, pack, x) == x


@pytest.mark.xfail(
    strict=True,
    reason="C4 (unfixed): batt_soc is 0.0 when no SOC is known yet, and permanently "
    "for a REST-only cascade slave (cmsBattSoc 0); the model returns 'unknown'.",
)
@pytest.mark.parametrize(
    ("bms", "pack", "cms"),
    [(None, None, None), (None, None, 0)],
    ids=["empty", "slave"],
)
def test_soc_unknown_is_not_zero(
    bms: int | None, pack: int | None, cms: int | None
) -> None:
    """Unknown SOC must not be reported as 0 %.

    Lean: EcoflowModel.Soc.select_unknown, select_rest_only_slave_unknown,
    select_zero_only_from_unit
    """
    assert soc_select(bms, pack, cms) is None
    assert _batt_soc(bms, pack, cms) != 0.0


def test_cascade_slave_soc_survives_refresh() -> None:
    """A REST refresh (cmsBattSoc 0, no pack keys) keeps the pack SOC from MQTT.

    Lean: EcoflowModel.Merge.merge_untouched with
    EcoflowModel.Soc.select_slave_uses_pack
    """
    rest = MagicMock()
    rest.get_quota = AsyncMock(return_value={"cmsBattSoc": 0, "powGetSysGrid": 10})
    device = StreamUltraDevice(sn="BK31", product_name="STREAM AC Pro", rest=rest)
    device._on_message("BK31", {"soc": 57, "vol": 51200})  # pyright: ignore[reportPrivateUsage]
    status = asyncio.run(device.refresh())
    assert status.batt_soc == 57
