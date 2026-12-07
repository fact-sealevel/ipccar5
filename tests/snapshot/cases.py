"""
CLI runs used by the snapshot tests, shared by make_snapshots.py (which runs
them on a reference git ref, such as main) and test_snapshots.py (which runs
them on the current code).

Each case is one CLI call. Its output files are named <case>_<output>.nc.
"""

from pathlib import Path

import numpy as np
import xarray as xr

HERE = Path(__file__).parent
INPUT_DIR = HERE / "inputs"
SNAPSHOT_DIR = HERE / "snapshots"

# Number of samples in inputs/climate.nc. Icesheets needs nsamps to match it.
NCLIMATE_SAMPLES = 40

GLACIER_OUTPUTS = {
    "global": "--global-output-file",
    "local": "--local-output-file",
}

ICESHEET_OUTPUTS = {
    f"{scope}_{sheet}": f"--{scope}-{sheet}-output-file"
    for scope in ("global", "local")
    for sheet in ("gis", "ais", "wais", "eais")
}


def _glaciers(*extra):
    return (
        "glaciers",
        [
            "--climate-data-file",
            "{inputs}/climate.nc",
            "--glacier-fraction-file",
            "{inputs}/glacier_fraction.txt",
            "--location-file",
            "{inputs}/locations.lst",
            "--fingerprint-dir",
            "{inputs}",
            "--pipeline-id",
            "snapshot",
            *extra,
        ],
        GLACIER_OUTPUTS,
    )


def _icesheets(*extra):
    return (
        "icesheets",
        [
            "--climate-data-file",
            "{inputs}/climate.nc",
            "--icesheet-fraction-file",
            "{inputs}/icesheet_fraction.txt",
            "--location-file",
            "{inputs}/locations.lst",
            "--fingerprint-dir",
            "{inputs}",
            "--pipeline-id",
            "snapshot",
            *extra,
        ],
        ICESHEET_OUTPUTS,
    )


# case name -> (subcommand, arguments, {output name: output option})
CASES = {
    "glaciers_ssp585": _glaciers("--scenario", "ssp585", "--nsamps", "40"),
    "glaciers_ssp585_gmip0": _glaciers(
        "--scenario", "ssp585", "--nsamps", "40", "--use-gmip", "0"
    ),
    "glaciers_ssp585_mt": _glaciers(
        "--scenario", "ssp585", "--nmsamps", "7", "--ntsamps", "5"
    ),
    # Temperature target scenario: pools samples across the file's scenarios
    "glaciers_tlim": _glaciers("--scenario", "tlim2.0win1.0", "--nsamps", "40"),
    "icesheets_ssp585": _icesheets(
        "--scenario", "ssp585", "--nsamps", str(NCLIMATE_SAMPLES)
    ),
    "icesheets_ssp245": _icesheets(
        "--scenario", "ssp245", "--nmsamps", "8", "--ntsamps", "5"
    ),
}


def cli_args(case: str, inputs: Path, outputs: Path) -> list[str]:
    """The CLI arguments for case, writing its outputs into outputs."""
    subcommand, args, output_opts = CASES[case]
    args = [a.format(inputs=inputs) for a in args]
    for name, opt in output_opts.items():
        args += [opt, str(outputs / f"{case}_{name}.nc")]
    return [subcommand, *args]


def output_files(case: str) -> list[str]:
    return [f"{case}_{name}.nc" for name in CASES[case][2]]


def assert_same_output(actual_path: Path, expected_path: Path) -> None:
    """
    Assert that two output files hold the same projections: identical dims,
    coords, attributes (other than the creation time in 'history') and dtypes,
    with sea-level values equal to within float32 rounding.
    """
    with (
        xr.open_dataset(actual_path) as actual,
        xr.open_dataset(expected_path) as expected,
    ):
        for ds in (actual, expected):
            ds.attrs.pop("history", None)

        assert actual.attrs == expected.attrs
        assert set(actual.data_vars) == set(expected.data_vars)
        for name in expected.variables:
            a, e = actual[name], expected[name]
            assert a.dims == e.dims, name
            assert a.dtype == e.dtype, name
            assert a.attrs == e.attrs, name
            assert a.encoding.get("dtype") == e.encoding.get("dtype"), name
            if name == "sea_level_change":
                np.testing.assert_allclose(a.values, e.values, rtol=1e-6, atol=0)
            else:
                np.testing.assert_array_equal(a.values, e.values)
