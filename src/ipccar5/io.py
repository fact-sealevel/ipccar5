"""
Logic for application IO.
"""

import os
import re
import time

import h5py
from netCDF4 import Dataset  # pylint: disable=no-name-in-module
import numpy as np
from scipy import interpolate as interp
import xarray as xr

from ipccar5.climate_io import read_climate_variable
from ipccar5.core import (
    ClimateData,
    RegionalFractions,
)

# Name of the sea-level variable in output files
SEA_LEVEL_VARIABLE = "sea_level_change"


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------


def read_climate(
    climate_fname: str | os.PathLike,
    scenario: str,
    variable: str = "surface_temperature",
    twinyear_start: int = 2020,
    twinyear_end: int = 2100,
) -> ClimateData:
    """
    Read the FaIR ensemble of variable for scenario from a climate-step file,
    as [years, samples].

    For a standard scenario the file is read with climate_io.read_climate_variable,
    which accepts both the new layout (variables at the root, dims (sample, year),
    'scenario' attribute) and the old layout (variables in a group named after the
    scenario, dims (years, samples)); old-layout files give a FutureWarning. Years
    come from the file's 'year' coordinate, or are assumed to start in 1750 if it
    has none.

    A temperature target scenario, 'tlim<target>win<window>', needs the older
    multi-scenario hdf5 file: it pools the samples of every scenario in the file
    and keeps those whose maximum surface temperature between twinyear_start and
    twinyear_end is within window of target. Years are assumed to start in 1750.
    """
    scenario_test = re.search(r"^tlim(\d*\.?\d+)win(\d*\.?\d+)$", scenario)
    if not scenario_test:
        da = read_climate_variable(climate_fname, scenario, variable)
        if "year" in da.coords:
            years = da["year"].values
        else:
            years = np.arange(1750, 1750 + da.sizes["year"])
        return ClimateData(samples=da.values, years=years)

    with h5py.File(climate_fname, "r") as hf:
        samps = []
        temp_samps = []
        for this_scenario in hf.keys():
            if this_scenario == "year":
                continue
            try:
                these_samps = hf[this_scenario][variable][()]
                these_temp_samps = hf[this_scenario]["surface_temperature"][()]
            except Exception:
                raise ValueError(
                    "Cannot extract data for this combination: {} - {}.".format(
                        scenario, variable
                    )
                )
            samps.extend(these_samps.T)
            temp_samps.extend(these_temp_samps.T)
        samps = np.array(samps).T
        temp_samps = np.array(temp_samps).T

    years = np.arange(1750, 1750 + samps.shape[0])

    # Keep the samples within the target window
    temp_target = float(scenario_test.group(1))
    temp_target_window = float(scenario_test.group(2))
    window_years_idx = np.flatnonzero(
        np.logical_and(years >= twinyear_start, years <= twinyear_end)
    )
    samps_max = np.nanmax(temp_samps[window_years_idx, :], axis=0)
    match_idx = np.logical_and(
        samps_max >= temp_target - temp_target_window,
        samps_max <= temp_target + temp_target_window,
    )
    samps = samps[:, match_idx]

    return ClimateData(samples=samps, years=years)


def read_regional_fractions(fname: str | os.PathLike) -> RegionalFractions:
    """
    Read a glacier or icesheet fraction file.

    The header line is 'region, <year>, <year>, ...'; each following line is
    '<region name>, <fraction>, <fraction>, ...'.
    """
    fractions = []
    region_names = []
    with open(fname, "r", encoding="utf-8") as fp:
        header_items = re.split(r",\s*", fp.readline())
        years = np.array([int(x) for x in header_items[1:]])

        for line in fp:
            line_parts = re.split(r",\s*", line.rstrip())
            region_names.append(line_parts[0])
            fractions.append([float(x) for x in line_parts[1:]])

    return RegionalFractions(
        region_names=region_names, years=years, fractions=np.array(fractions)
    )


def read_location_file(
    location_file: str | os.PathLike,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Read a tab-separated location file of name, id, lat and lon. Lines
    starting with '#' are skipped.

    Returns (names, ids, lats, lons).
    """
    names = []
    ids = []
    lats = []
    lons = []
    comment_regex = re.compile(r"^#")

    with open(location_file, "r") as f:
        for line in f:
            if re.search(comment_regex, line):
                continue
            (this_name, this_id, this_lat, this_lon) = line.split("\t")
            names.append(this_name)
            ids.append(int(this_id))
            lats.append(float(this_lat))
            lons.append(float(this_lon))

    return (np.array(names), np.array(ids), np.array(lats), np.array(lons))


def read_fingerprint(
    fname: str | os.PathLike,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Read a fingerprint file. Returns (fp [nlat, nlon], lats, lons).
    """
    with Dataset(fname, "r") as nc_fid:
        fp = nc_fid.variables["fp"][:, :]
        fp_lats = nc_fid.variables["lat"][:]
        fp_lons = nc_fid.variables["lon"][:]
    return (fp, fp_lats, fp_lons)


def assign_fingerprint(
    fp_filename: str | os.PathLike, qlats: np.ndarray, qlons: np.ndarray
) -> np.ndarray:
    """
    Interpolate the fingerprint in fp_filename to the sites at qlats
    [-90, 90] and qlons [-180, 180]. Returns one coefficient per site.
    """
    (fp, fp_lats, fp_lons) = read_fingerprint(fp_filename)

    lat_sort = np.argsort(fp_lats)
    fp_interp = interp.RectBivariateSpline(
        fp_lats[lat_sort], fp_lons, fp[lat_sort, :], kx=1, ky=1
    )
    return fp_interp.ev(qlats, np.mod(qlons, 360)) * 1000


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------


def make_global_ds(
    samps: np.ndarray,
    data_years: np.ndarray,
    description: str,
    scenario: str,
    baseyear: int,
    source: str | None = None,
) -> xr.Dataset:
    """
    Build a global projection dataset with dims (samples, years, locations),
    from samps shaped [samples, years]. Global projections have a single
    location with id -1 and lat/lon set to inf.
    """
    attrs = {
        "description": description,
        "history": "Created " + time.ctime(time.time()),
    }
    if source is not None:
        attrs["source"] = source
    attrs["baseyear"] = baseyear
    attrs["scenario"] = scenario

    return xr.Dataset(
        data_vars={
            SEA_LEVEL_VARIABLE: (
                ("samples", "years", "locations"),
                np.asarray(samps, dtype=np.float32)[:, :, np.newaxis],
                {"units": "mm"},
            ),
            "lat": (
                ("locations",),
                np.array([np.float32(np.inf)], dtype=np.float32),
            ),
            "lon": (
                ("locations",),
                np.array([np.float32(np.inf)], dtype=np.float32),
            ),
        },
        coords={
            "samples": np.arange(samps.shape[0]),
            "years": data_years,
            "locations": [-1],
        },
        attrs=attrs,
    )


def write_global_projection(ds: xr.Dataset, out_name: str | os.PathLike) -> None:
    ds.to_netcdf(
        out_name,
        mode="w",
        format="NETCDF4",
        engine="netcdf4",
        encoding={SEA_LEVEL_VARIABLE: {"zlib": True, "complevel": 4}},
    )


# Missing value for the local netCDF files
LOCAL_MISSING_VALUE = np.nan


def make_local_ds(
    local_sl,
    data_years: np.ndarray,
    site_ids: np.ndarray,
    site_lats: np.ndarray,
    site_lons: np.ndarray,
    description: str,
    scenario: str,
    baseyear: int,
) -> xr.Dataset:
    """
    Build a local projection dataset with dims (samples, years, locations),
    from local_sl shaped [samples, years, sites].
    """
    return xr.Dataset(
        {
            SEA_LEVEL_VARIABLE: (
                ("samples", "years", "locations"),
                local_sl,
                {"units": "mm", "missing_value": LOCAL_MISSING_VALUE},
            ),
            "lat": (("locations"), site_lats),
            "lon": (("locations"), site_lons),
        },
        coords={
            "years": data_years,
            "locations": site_ids,
            "samples": np.arange(local_sl.shape[0]),
        },
        attrs={
            "description": description,
            "history": "Created " + time.ctime(time.time()),
            "source": "SLR Framework: AR5 workflow",
            "scenario": scenario,
            "baseyear": baseyear,
        },
    )


def write_local_projection(ds: xr.Dataset, out_name: str | os.PathLike) -> None:
    ds.to_netcdf(
        out_name,
        encoding={
            SEA_LEVEL_VARIABLE: {
                "dtype": "f4",
                "zlib": True,
                "complevel": 4,
                "_FillValue": LOCAL_MISSING_VALUE,
            }
        },
    )
