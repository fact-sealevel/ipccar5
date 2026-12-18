"""
Tests for io.read_climate, which reads climate-step (FaIR) files in both the
new layout (variables at the root, dims (sample, year), 'scenario' attribute)
and the old layout (variables in a group named after the scenario, dims
(years, samples), 'Scenario' attribute). Old-layout files give a FutureWarning.
"""

import warnings

import numpy as np
import pytest
import xarray as xr

from ipccar5.io import read_climate

SCENARIO = "ssp585"
YEARS = np.arange(1750, 1760)
NSAMPS = 4


def temperature(offset=0.0) -> np.ndarray:
    """Distinct values shaped [years, samples]."""
    return (
        np.arange(len(YEARS) * NSAMPS, dtype="float32").reshape(len(YEARS), NSAMPS)
        + offset
    )


def write_new_layout(path, dims=("sample", "year"), attrs=None):
    data = temperature() if dims[0] == "year" else temperature().T
    coords = {"year": YEARS, "sample": np.arange(NSAMPS)}
    xr.Dataset(
        {"surface_temperature": (dims, data, {"units": "degC"})},
        coords={d: coords[d] for d in dims},
        attrs={"scenario": SCENARIO} if attrs is None else attrs,
    ).to_netcdf(path)
    return path


def write_old_layout(path, scenarios=(SCENARIO,), year_coord=True, label=None):
    """
    A root 'year' variable and one group per scenario, dims (years, samples).
    Each group's 'Scenario' attribute is its name, or label if given.
    """
    xr.Dataset(coords={"year": YEARS}).to_netcdf(path)
    for i, scenario in enumerate(scenarios):
        xr.Dataset(
            {"surface_temperature": (("years", "samples"), temperature(offset=i))},
            coords={"years": YEARS} if year_coord else {},
            attrs={"Scenario": label or scenario},
        ).to_netcdf(path, mode="a", group=scenario)
    return path


def read_without_warnings(path, scenario=SCENARIO):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return read_climate(path, scenario)


def test_new_layout(tmp_path):
    climate = read_without_warnings(write_new_layout(tmp_path / "climate.nc"))

    np.testing.assert_array_equal(climate.samples, temperature())
    np.testing.assert_array_equal(climate.years, YEARS)


def test_new_layout_in_year_sample_order(tmp_path):
    path = write_new_layout(tmp_path / "climate.nc", dims=("year", "sample"))

    climate = read_without_warnings(path)

    np.testing.assert_array_equal(climate.samples, temperature())


def test_old_layout_warns(tmp_path):
    with pytest.warns(FutureWarning, match="legacy climate file layout"):
        climate = read_climate(write_old_layout(tmp_path / "climate.nc"), SCENARIO)

    np.testing.assert_array_equal(climate.samples, temperature())
    np.testing.assert_array_equal(climate.years, YEARS)


def test_both_layouts_give_the_same_result(tmp_path):
    new = read_without_warnings(write_new_layout(tmp_path / "new.nc"))
    with pytest.warns(FutureWarning):
        old = read_climate(write_old_layout(tmp_path / "old.nc"), SCENARIO)

    assert new.samples.dtype == old.samples.dtype
    np.testing.assert_array_equal(new.samples, old.samples)
    np.testing.assert_array_equal(new.years, old.years)


def test_old_layout_without_year_coordinate_starts_in_1750(tmp_path):
    path = write_old_layout(tmp_path / "climate.nc", year_coord=False)

    with pytest.warns(FutureWarning):
        climate = read_climate(path, SCENARIO)

    np.testing.assert_array_equal(climate.years, np.arange(1750, 1750 + len(YEARS)))


@pytest.mark.parametrize("layout", ["new", "old"])
def test_wrong_scenario_raises(tmp_path, layout):
    path = tmp_path / "climate.nc"
    if layout == "new":
        write_new_layout(path)
    else:
        # A group named after the requested scenario, but labelled as another
        write_old_layout(path, scenarios=("ssp245",), label="ssp585")

    with pytest.raises(ValueError, match="scenario"):
        read_climate(path, "ssp245")


def test_missing_scenario_group_raises(tmp_path):
    path = write_old_layout(tmp_path / "climate.nc")

    with pytest.raises(ValueError, match="'ssp245' group"):
        read_climate(path, "ssp245")


def test_new_layout_without_scenario_attribute_raises(tmp_path):
    path = write_new_layout(tmp_path / "climate.nc", attrs={})

    with pytest.raises(ValueError, match="no 'scenario' attribute"):
        read_climate(path, SCENARIO)


def test_temperature_target_scenario_pools_and_filters(tmp_path):
    """tlim scenarios still use the multi-scenario hdf5 reader, unchanged."""
    years = np.arange(1750, 2101)
    path = tmp_path / "twolayer.nc"
    xr.Dataset(coords={"year": years}).to_netcdf(path)
    # Each scenario has two samples whose peak warming over 2020-2100 is
    # 1.0 and 3.0 (ssp126) or 1.5 and 2.0 (ssp585)
    for scenario, peaks in [("ssp126", [1.0, 3.0]), ("ssp585", [1.5, 2.0])]:
        ramp = np.clip((years - 1850) / (2100 - 1850), 0, None)[:, None]
        xr.Dataset(
            {"surface_temperature": (("years", "samples"), ramp * np.array(peaks))},
            attrs={"Scenario": scenario},
        ).to_netcdf(path, mode="a", group=scenario)

    climate = read_without_warnings(path, scenario="tlim1.75win0.3")

    # Pools all four samples and keeps those peaking within 1.45-2.05
    np.testing.assert_allclose(climate.samples[-1], [1.5, 2.0])
    np.testing.assert_array_equal(climate.years, years)
