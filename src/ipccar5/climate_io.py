import warnings

import numpy as np
import xarray as xr

LEGACY_DIMS = {"samples": "sample", "years": "year", "layers": "layer"}


def read_climate_variable(path, scenario: str, variable: str) -> xr.DataArray:
    """
    Read one variable from a climate-step file, with dims (year, sample) or
    (year, sample, layer).

    Files in the legacy layouts are converted, with a FutureWarning.
    """
    ds = xr.load_dataset(path, engine="netcdf4")
    legacy = variable not in ds
    if legacy:  # legacy climate.nc: variables are in a group named after the scenario
        try:
            ds = xr.load_dataset(path, engine="netcdf4", group=scenario)
        except OSError:
            ds = xr.Dataset()
        if variable not in ds:
            raise ValueError(
                f"No '{variable}' in {path}, either at the root or in a "
                f"'{scenario}' group"
            )

    found = ds.attrs.get("scenario", ds.attrs.get("Scenario"))
    if found is None and not legacy:
        raise ValueError(f"{path} has no 'scenario' attribute")
    if found is not None and found != scenario:
        raise ValueError(f"{path} is for scenario '{found}', not '{scenario}'")

    da = ds[variable]
    if "locations" in da.dims:  # legacy gsat.nc, oceantemp.nc and ohc.nc
        da = da.isel(locations=0, drop=True)
        legacy = True
    old_dims = {old: new for old, new in LEGACY_DIMS.items() if old in da.dims}
    if old_dims:
        da = da.rename(old_dims)
        legacy = True

    if legacy:
        warnings.warn(
            f"{path} uses a legacy climate file layout. Support for it will be "
            "removed in a future release.",
            FutureWarning,
            stacklevel=2,
        )
    da = da.transpose("year", "sample", ...)
    # Contiguous, so that means over years match the previous h5py readers exactly
    return da.copy(data=np.ascontiguousarray(da.values))
