"""
Check that the GMSL files written by the CLI follow the FACTS GMSL projection
layout described at
https://fact-sealevel.github.io/module_contributor_docs/facts_projection_objects/

Required:
- data variable sea_level_change, float64, units "mm"
- dimensions sample, year, budget_term, source_region (in any order)
- sample: integers 0 .. nsamps-1; year: pyear_start .. pyear_end by pyear_step
- budget_term: length 1, one of the FACTS budget terms
- global attributes scenario and baseyear
Recommended (checked too): global attributes Conventions, title, source, history
"""

from datetime import datetime
from importlib.metadata import version

import numpy as np
import pytest
import xarray as xr
from click.testing import CliRunner

from ipccar5.cli import main
from ipccar5.core import GLACIER_REGIONS

BUDGET_TERMS = {
    "icesheets",
    "glaciers",
    "landwaterstorage",
    "sterodynamics",
    "verticallandmotion",
}
GMSL_DIMS = {"sample", "year", "budget_term", "source_region"}

SCENARIO = "ssp585"
BASEYEAR = 2005
NSAMPS = 40
PYEARS = (2020, 2150, 10)
CLIMATE_YEARS = np.arange(1750, 2301)


# ---------------------------------------------------------------------------
# Inputs and CLI runs
# ---------------------------------------------------------------------------


def write_inputs(path):
    """Write a FaIR-style climate file and glacier and icesheet fraction files."""
    rng = np.random.default_rng(0)
    trend = np.clip(CLIMATE_YEARS - 1850, 0, None) / 250 * 2.6
    temp = trend[:, None] + rng.normal(0.0, 0.25, (len(CLIMATE_YEARS), NSAMPS))
    xr.Dataset(coords={"year": CLIMATE_YEARS}).to_netcdf(path / "climate.nc")
    xr.Dataset(
        {"surface_temperature": (("years", "samples"), temp.astype("float32"))},
        coords={"years": CLIMATE_YEARS, "samples": np.arange(NSAMPS)},
        attrs={"Scenario": SCENARIO},
    ).to_netcdf(path / "climate.nc", mode="a", group=SCENARIO)

    frac_years = np.arange(2000, 2301)

    def write_fractions(fname, names, fractions):
        with open(path / fname, "w") as f:
            f.write("region, " + ", ".join(str(y) for y in frac_years) + "\n")
            for name, row in zip(names, fractions):
                f.write(name + ", " + ", ".join(f"{x:.6f}" for x in row) + "\n")

    glac = rng.random((len(GLACIER_REGIONS), len(frac_years)))
    write_fractions(
        "glacier_fraction.txt",
        [fpid for _, _, fpid in GLACIER_REGIONS],
        glac / glac.sum(axis=0),
    )
    write_fractions(
        "icesheet_fraction.txt",
        ["wais", "eais"],
        [np.full(len(frac_years), 0.7), np.full(len(frac_years), 0.3)],
    )


def common_args(inputs):
    return [
        "--scenario",
        SCENARIO,
        "--climate-data-file",
        str(inputs / "climate.nc"),
        "--start-year",
        str(BASEYEAR),
        "--pyear-start",
        str(PYEARS[0]),
        "--pyear-end",
        str(PYEARS[1]),
        "--pyear-step",
        str(PYEARS[2]),
        "--nsamps",
        str(NSAMPS),
        "--pipeline-id",
        "test",
    ]


def run_cli(args):
    result = CliRunner().invoke(main, args)
    if result.exception:
        raise result.exception
    assert result.exit_code == 0, result.output


# output name -> (budget_term, expected source_region values)
EXPECTED = {
    "glaciers_global": ("glaciers", ["global"]),
    "glaciers_regions": (
        "glaciers",
        sorted(f"rgi{rgi_id:02d}" for rgi_id, _, _ in GLACIER_REGIONS),
    ),
    "icesheets_gis": ("icesheets", ["gis"]),
    "icesheets_ais": ("icesheets", ["ais"]),
    "icesheets_wais": ("icesheets", ["wais"]),
    "icesheets_eais": ("icesheets", ["eais"]),
}


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    """Run both CLI commands once; return {output name: path}."""
    inputs = tmp_path_factory.mktemp("inputs")
    out = tmp_path_factory.mktemp("outputs")
    write_inputs(inputs)
    paths = {name: out / f"{name}.nc" for name in EXPECTED}

    run_cli(
        [
            "glaciers",
            *common_args(inputs),
            "--glacier-fraction-file",
            str(inputs / "glacier_fraction.txt"),
            "--global-output-file",
            str(paths["glaciers_global"]),
            "--global-regions-output-file",
            str(paths["glaciers_regions"]),
        ]
    )
    run_cli(
        [
            "icesheets",
            *common_args(inputs),
            "--icesheet-fraction-file",
            str(inputs / "icesheet_fraction.txt"),
            *[
                arg
                for sheet in ("gis", "ais", "wais", "eais")
                for arg in (
                    f"--global-{sheet}-output-file",
                    str(paths[f"icesheets_{sheet}"]),
                )
            ],
        ]
    )
    return paths


@pytest.fixture(params=list(EXPECTED))
def output(request, outputs):
    """(name, dataset) for each output file."""
    with xr.open_dataset(outputs[request.param]) as ds:
        yield request.param, ds.load()


# ---------------------------------------------------------------------------
# Required
# ---------------------------------------------------------------------------


def test_sea_level_change_variable(output):
    _, ds = output
    assert list(ds.data_vars) == ["sea_level_change"]
    slc = ds["sea_level_change"]
    assert slc.dtype == np.float64
    assert slc.attrs["units"] == "mm"


def test_dimensions(output):
    _, ds = output
    assert set(ds["sea_level_change"].dims) == GMSL_DIMS
    assert set(ds.dims) == GMSL_DIMS


def test_sample_coordinate(output):
    _, ds = output
    assert np.issubdtype(ds["sample"].dtype, np.integer)
    np.testing.assert_array_equal(ds["sample"].values, np.arange(NSAMPS))


def test_year_coordinate(output):
    _, ds = output
    assert np.issubdtype(ds["year"].dtype, np.integer)
    start, end, step = PYEARS
    np.testing.assert_array_equal(ds["year"].values, np.arange(start, end + 1, step))


def test_budget_term_coordinate(output):
    name, ds = output
    budget_term, _ = EXPECTED[name]
    assert ds.sizes["budget_term"] == 1
    assert ds["budget_term"].item() in BUDGET_TERMS
    assert ds["budget_term"].item() == budget_term


def test_source_region_coordinate(output):
    name, ds = output
    _, source_regions = EXPECTED[name]
    assert list(ds["source_region"].values) == source_regions


def test_required_global_attributes(output):
    _, ds = output
    assert ds.attrs["scenario"] == SCENARIO
    assert ds.attrs["baseyear"] == BASEYEAR


def test_values_are_finite(output):
    _, ds = output
    assert np.isfinite(ds["sea_level_change"].values).all()


# ---------------------------------------------------------------------------
# Recommended
# ---------------------------------------------------------------------------


def test_recommended_global_attributes(output):
    _, ds = output
    assert ds.attrs["Conventions"].startswith("CF-")
    assert ds.attrs["title"]
    assert ds.attrs["source"] == f"FACTS2 ipccar5 {version('ipccar5')}"
    # history starts with the creation time, e.g. 2026-10-16T22:42:20Z
    created = ds.attrs["history"].split(": ", 1)[0]
    datetime.strptime(created, "%Y-%m-%dT%H:%M:%SZ")
