"""
Logic for application IO.
"""

from datetime import datetime, timezone
from importlib.metadata import version
import os
import re

import h5py
import numpy as np
import xarray as xr

from ipccar5.climate_io import read_climate_variable
from ipccar5.core import (
    ClimateData,
    RegionalFractions,
)

CF_CONVENTIONS = "CF-1.11"

# Name of the sea-level variable in GMSL output files
GMSL_VARIABLE = "sea_level_change"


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


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------


def make_gmsl_ds(
    samps: np.ndarray,
    nsamps: int,
    data_years: np.ndarray,
    pipeline_id: str,
    baseyear: int,
    scenario: str,
    budget_term: str,
    source_region: str | list[str],
    module_name: str,
    region_names: list[str] | None = None,
) -> xr.Dataset:
    """
    Build a GMSL dataset with dims (sample, year, budget_term, source_region).

    Pass a single source_region with samps shaped [samples, years], or a list
    of source regions with samps shaped [samples, years, regions].
    """
    if isinstance(source_region, str):
        source_region = [source_region]
        samps = samps[:, :, np.newaxis]
    # Add a length-1 budget_term axis: [samples, years, 1, regions]
    samps = samps[:, :, np.newaxis, :]
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    ds = xr.Dataset(
        {
            GMSL_VARIABLE: (
                ("sample", "year", "budget_term", "source_region"),
                samps,
                {
                    "long_name": f"global mean sea-level change relative to {baseyear}",
                    "units": "mm",
                },
            )
        },
        coords={
            "sample": (
                ("sample",),
                np.arange(nsamps),
                {"long_name": "sample index"},
            ),
            "year": (
                ("year",),
                data_years,
                {"long_name": "calendar year"},
            ),
            "budget_term": (
                ("budget_term",),
                [budget_term],
                {"long_name": "sea-level budget term"},
            ),
            "source_region": (
                ("source_region",),
                source_region,
                {"long_name": "source region of the sea-level contribution"},
            ),
        },
        attrs={
            "Conventions": CF_CONVENTIONS,
            "title": f"Global mean sea-level contribution from {module_name}",
            "source": f"FACTS2 ipccar5 {version('ipccar5')}",
            "history": f"{created}: created by FACTS2 pipeline {pipeline_id}",
            "baseyear": baseyear,
            "scenario": scenario,
        },
    )
    if region_names is not None:
        # Kept as an attribute rather than a coordinate so files from different
        # modules can still be concatenated along source_region.
        ds["source_region"].attrs["region_names"] = ", ".join(
            f"{key}: {name}" for key, name in zip(source_region, region_names)
        )
    return ds


def write_gmsl_projection(ds: xr.Dataset, gslr_out_name: str) -> None:
    ds.to_netcdf(
        gslr_out_name,
        mode="w",
        format="NETCDF4",
        engine="netcdf4",
        encoding={GMSL_VARIABLE: {"zlib": True, "complevel": 4}},
    )
