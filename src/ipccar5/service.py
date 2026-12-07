"""
Services the UI provides to our lovely users.
"""

import logging
import os

import dask.array as da
import numpy as np

from ipccar5.core import (
    apply_regional_fractions,
    fit_glaciers,
    fit_icesheets,
    localize,
    preprocess,
    project_glaciers,
    project_icesheets,
)
from ipccar5.io import (
    assign_fingerprint,
    make_global_ds,
    make_local_ds,
    read_climate,
    read_location_file,
    read_regional_fractions,
    write_global_projection,
    write_local_projection,
)

logger = logging.getLogger(__name__)

# Icesheets always runs over the full temperature record
ICESHEETS_END_YEAR = 2301


def run_glaciers(
    *,
    scenario,
    climate_data_file,
    refyear_start,
    refyear_end,
    start_year,
    end_year,
    use_gmip,
    rng_seed,
    pyear_start,
    pyear_end,
    pyear_step,
    nmsamps,
    ntsamps,
    nsamps,
    pipeline_id,
    global_output_file,
    glacier_fraction_file,
    location_file,
    chunksize,
    fingerprint_dir,
    local_output_file=None,
) -> None:
    """
    Project the glacier contribution to global sea level, then localize it to
    the sites in location_file using regional glacier fingerprints.
    """
    climate = read_climate(climate_data_file, scenario)

    temperature = preprocess(
        climate,
        scenario=scenario,
        refyear_start=refyear_start,
        refyear_end=refyear_end,
        start_year=start_year,
        end_year=end_year,
    )
    fit = fit_glaciers(start_year=start_year, use_gmip=use_gmip)

    targyears = np.arange(pyear_start, pyear_end + 1, pyear_step)
    gslr, years = project_glaciers(
        temperature,
        fit,
        rng_seed=rng_seed,
        targyears=targyears,
        nmsamps=nmsamps,
        ntsamps=ntsamps,
        nsamps=nsamps,
    )

    ds = make_global_ds(
        samps=gslr,
        data_years=years,
        description="Global SLR contribution from glaciers and ice caps according to AR5 workflow",
        scenario=scenario,
        baseyear=start_year,
        source="FACTS: {0}".format(pipeline_id),
    )
    write_global_projection(ds, global_output_file)

    # Split the global projections by glacier region.
    # Note: The glacier fractions were derived from the Kopp14 workflow. Glacier
    # region 4 is not represented and region 7 is represented twice. This is
    # consistent with the K14 workflow, so it's been carried over to this.
    fractions = read_regional_fractions(glacier_fraction_file)
    gicsamps = apply_regional_fractions(gslr, fractions, years)

    # Localize each region's contribution with its fingerprint and sum over regions
    (_, site_ids, site_lats, site_lons) = read_location_file(location_file)
    (nsamps_out, _, nyears) = gicsamps.shape
    local_sl = da.zeros((nsamps_out, nyears, len(site_ids)), chunks=(-1, -1, chunksize))
    for i, region_name in enumerate(fractions.region_names):
        regionfp = assign_fingerprint(
            os.path.join(fingerprint_dir, "fprint_{0}.nc".format(region_name)),
            site_lats,
            site_lons,
        )
        local_sl += localize(gicsamps[:, i, :], regionfp, chunksize)

    if local_output_file:
        ds = make_local_ds(
            local_sl,
            data_years=years,
            site_ids=site_ids,
            site_lats=site_lats,
            site_lons=site_lons,
            description="Local SLR contributions from glaciers according to AR5 workflow",
            scenario=scenario,
            baseyear=start_year,
        )
        write_local_projection(ds, local_output_file)


def run_icesheets(
    *,
    scenario,
    climate_data_file,
    icesheet_fraction_file,
    refyear_start,
    refyear_end,
    start_year,
    rng_seed,
    pyear_start,
    pyear_end,
    pyear_step,
    nmsamps,
    ntsamps,
    nsamps,
    pipeline_id,
    global_gis_output_file,
    global_ais_output_file,
    global_wais_output_file,
    global_eais_output_file,
    location_file,
    chunksize,
    fingerprint_dir,
    local_gis_output_file,
    local_ais_output_file,
    local_wais_output_file,
    local_eais_output_file,
) -> None:
    """
    Project the GIS and AIS contributions to global sea level, then localize
    them to the sites in location_file using ice sheet fingerprints.
    """
    climate = read_climate(climate_data_file, scenario)
    antarctic_fractions = read_regional_fractions(icesheet_fraction_file)

    temperature = preprocess(
        climate,
        scenario=scenario,
        refyear_start=refyear_start,
        refyear_end=refyear_end,
        start_year=start_year,
        end_year=ICESHEETS_END_YEAR,
    )
    fit = fit_icesheets(scenario)

    targyears = np.arange(pyear_start, pyear_end + 1, pyear_step)
    projection = project_icesheets(
        temperature,
        fit,
        antarctic_fractions,
        rng_seed=rng_seed,
        targyears=targyears,
        cyear_start=pyear_start,
        cyear_end=pyear_end,
        nmsamps=nmsamps,
        ntsamps=ntsamps,
        nsamps=nsamps,
    )

    # Write the global projections, one file per ice source
    global_outputs = {
        "GIS": (projection.gis, global_gis_output_file),
        "AIS": (projection.ais, global_ais_output_file),
        "WAIS": (projection.wais, global_wais_output_file),
        "EAIS": (projection.eais, global_eais_output_file),
    }
    for ice_source, (samps, output_file) in global_outputs.items():
        if output_file is None:
            continue
        ds = make_global_ds(
            samps=samps,
            data_years=projection.years,
            description=f"Global SLR contribution from {ice_source} from the  ice sheet projection approach adopted by IPCC AR5 WG1",
            scenario=scenario,
            baseyear=start_year,
        )
        write_global_projection(ds, output_file)

    # Localize the projections with the ice sheet fingerprints
    (_, site_ids, site_lats, site_lons) = read_location_file(location_file)

    def fingerprint(name):
        return assign_fingerprint(
            os.path.join(fingerprint_dir, f"fprint_{name}.nc"), site_lats, site_lons
        )

    gissl = localize(projection.gis, fingerprint("gis"), chunksize)
    waissl = localize(projection.wais, fingerprint("wais"), chunksize)
    eaissl = localize(projection.eais, fingerprint("eais"), chunksize)
    # Add up the east and west components for AIS total
    aissl = waissl + eaissl

    local_outputs = {
        "GIS": (gissl, local_gis_output_file),
        "AIS": (aissl, local_ais_output_file),
        "WAIS": (waissl, local_wais_output_file),
        "EAIS": (eaissl, local_eais_output_file),
    }
    for local_sl, output_file in local_outputs.values():
        if output_file is None:
            continue
        ds = make_local_ds(
            local_sl,
            data_years=projection.years,
            site_ids=site_ids,
            site_lats=site_lats,
            site_lons=site_lons,
            description="Local SLR contributions from icesheets according to AR5 workflow",
            scenario=scenario,
            baseyear=start_year,
        )
        write_local_projection(ds, output_file)
