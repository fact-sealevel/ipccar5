import numpy as np
import pytest
import xarray as xr

from ipccar5.io import read_climate

YEARS = np.arange(1750, 1760)
NSAMPS = 3
SCENARIO = "ssp585"


def make_temperature() -> np.ndarray:
    """Temperatures shaped [year, sample]."""
    return np.arange(len(YEARS) * NSAMPS, dtype="float32").reshape(len(YEARS), NSAMPS)


def write_flat_climate(path, dims=("year", "sample")):
    """Write a climate file in the current FaIR layout: data at the root."""
    data = make_temperature() if dims[0] == "year" else make_temperature().T
    xr.Dataset(
        {"surface_temperature": (dims, data)},
        coords={d: YEARS if d == "year" else np.arange(NSAMPS) for d in dims},
        attrs={"Scenario": SCENARIO},
    ).to_netcdf(path)
    return path


def write_grouped_climate(path):
    """Write a climate file in the legacy layout: data in a scenario group."""
    xr.Dataset(coords={"year": YEARS}).to_netcdf(path)
    xr.Dataset(
        {"surface_temperature": (("years", "samples"), make_temperature())},
        coords={"years": YEARS, "samples": np.arange(NSAMPS)},
        attrs={"Scenario": SCENARIO},
    ).to_netcdf(path, mode="a", group=SCENARIO)
    return path


def test_read_climate_flat_file(tmp_path):
    climate = read_climate(write_flat_climate(tmp_path / "climate.nc"), SCENARIO)

    np.testing.assert_array_equal(climate.samples, make_temperature())
    np.testing.assert_array_equal(climate.years, YEARS)


def test_read_climate_transposed_file(tmp_path):
    path = write_flat_climate(tmp_path / "climate.nc", dims=("sample", "year"))

    climate = read_climate(path, SCENARIO)

    np.testing.assert_array_equal(climate.samples, make_temperature())


def test_read_climate_checks_scenario(tmp_path):
    path = write_flat_climate(tmp_path / "climate.nc")

    with pytest.raises(ValueError, match="Scenario mismatch"):
        read_climate(path, "ssp245")


def test_read_climate_grouped_file(tmp_path):
    climate = read_climate(write_grouped_climate(tmp_path / "climate.nc"), SCENARIO)

    np.testing.assert_array_equal(climate.samples, make_temperature())
    np.testing.assert_array_equal(climate.years, YEARS)


def test_read_climate_wrong_dimension_names(tmp_path):
    path = write_flat_climate(tmp_path / "climate.nc", dims=("year", "ensemble"))

    with pytest.raises(ValueError, match="expected to have dimensions"):
        read_climate(path, SCENARIO)
