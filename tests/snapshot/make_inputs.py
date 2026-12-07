"""
Write the small synthetic inputs used by the snapshot tests into inputs/.

The inputs are committed, so this only needs to be rerun to change them (and
then the snapshots must be remade with make_snapshots.py).

    uv run python tests/snapshot/make_inputs.py
"""

import numpy as np
import xarray as xr

from cases import INPUT_DIR, NCLIMATE_SAMPLES

# Climate files are read as starting in 1750; icesheets runs to 2300
YEARS = np.arange(1750, 2301)

# Fraction file rows, in the order of glacier_fraction.txt
GLACIER_FPIDS = [
    "gis",
    "glac1",
    "glac2",
    "glac3",
    "glac5",
    "glac6",
    "glac7",
    "glac7",
    "glac8",
    "glac9",
    "glac10",
    "glac11",
    "glac12",
    "glac13",
    "glac14",
    "glac15",
    "glac16",
    "glac17",
]

LOCATIONS = [
    ("NewYork", 1, 40.7, -74.0),
    ("Sydney", 2, -33.9, 151.2),
    ("London", 3, 51.5, -0.1),
]


def write_climate(rng):
    """
    Write temperatures in the per-scenario group layout: a 'year' variable at
    the root and surface_temperature(years, samples) in a group per scenario.
    """
    path = INPUT_DIR / "climate.nc"
    xr.Dataset(coords={"year": YEARS}).to_netcdf(path)
    # Warming (K) reached by 2100 in each scenario
    for scenario, warming_2100 in [("ssp585", 2.6), ("ssp245", 1.8)]:
        trend = np.clip(YEARS - 1850, 0, None) / (2100 - 1850) * warming_2100
        noise = rng.normal(0.0, 0.25, (len(YEARS), NCLIMATE_SAMPLES))
        temp = (trend[:, None] + noise).astype("float32")
        xr.Dataset(
            {"surface_temperature": (("years", "samples"), temp)},
            coords={"years": YEARS},
            attrs={"Scenario": scenario},
        ).to_netcdf(path, mode="a", group=scenario)


def write_fractions(path, names, fractions, years):
    with open(path, "w") as f:
        f.write("region, " + ", ".join(str(y) for y in years) + "\n")
        for name, row in zip(names, fractions):
            f.write(name + ", " + ", ".join(f"{x:.6f}" for x in row) + "\n")


def write_fingerprints(rng):
    lat = np.linspace(-90, 90, 19)
    lon = np.arange(0, 360, 10.0)
    for fpid in sorted(set(GLACIER_FPIDS) | {"wais", "eais"}):
        fp = rng.uniform(-1.0, 1.5, (len(lat), len(lon))) * 1e-3
        xr.Dataset(
            {"fp": (("lat", "lon"), fp)}, coords={"lat": lat, "lon": lon}
        ).to_netcdf(INPUT_DIR / f"fprint_{fpid}.nc")


def main():
    INPUT_DIR.mkdir(exist_ok=True)
    rng = np.random.default_rng(20261207)

    write_climate(rng)

    frac_years = np.arange(2000, 2301)
    glac = rng.random((len(GLACIER_FPIDS), len(frac_years)))
    write_fractions(
        INPUT_DIR / "glacier_fraction.txt",
        GLACIER_FPIDS,
        glac / glac.sum(axis=0),
        frac_years,
    )
    wais = np.linspace(0.6, 0.8, len(frac_years))
    write_fractions(
        INPUT_DIR / "icesheet_fraction.txt",
        ["wais", "eais"],
        [wais, 1 - wais],
        frac_years,
    )

    write_fingerprints(rng)

    with open(INPUT_DIR / "locations.lst", "w") as f:
        for name, site_id, lat, lon in LOCATIONS:
            f.write(f"{name}\t{site_id}\t{lat}\t{lon}\n")


if __name__ == "__main__":
    main()
