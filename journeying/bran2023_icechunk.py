"""
BRAN2023 VirtualiZarr → Icechunk workflow

Virtualizes BRAN2023 NetCDF files from NCI Thredds into an Icechunk store
on Pawsey S3-compatible storage (Acacia).

Run in two phases:
  1. Virtualize each variable (can be parallelized)
  2. Merge variables and commit to Icechunk

Requirements:
  pip install "virtualizarr[hdf,icechunk]" xarray obstore obspec-utils
"""

import warnings
from pathlib import Path

import xarray as xr

warnings.filterwarnings(
    "ignore",
    message="Numcodecs codecs are not in the Zarr version 3 specification*",
    category=UserWarning,
)
warnings.filterwarnings(
    "ignore",
    category=DeprecationWarning,
    module="virtualizarr",
)

# =============================================================================
# Configuration - edit these
# =============================================================================

# Pawsey Acacia S3 config (create bucket first)
PAWSEY_CONFIG = {
    "bucket": "your-bucket-name",  # TODO: create and set
    "prefix": "bran2023/combined.icechunk",
    "endpoint_url": "https://projects.pawsey.org.au",  # Acacia endpoint - verify
    "region": "",  # empty for non-AWS S3
    # Credentials - better to use environment variables
    # "access_key_id": "...",
    # "secret_access_key": "...",
}

# NCI Thredds base URL for BRAN2023
THREDDS_BASE = "https://thredds.nci.org.au/thredds/fileServer/gb6/BRAN/BRAN2023"

# Variables to virtualize (matching your existing parquet files)
VARIABLES = [
    "ocean_temp",
    "ocean_salt",
    "ocean_u",
    "ocean_v",
    "ocean_w",
    "ocean_eta_t",
    "ocean_mld",
    "ocean_force",
    "ocean_tx_trans_int_z",
    "ocean_ty_trans_int_z",
    "ice_force",
    "atm_flux_diag",
]

# Year range
YEARS = range(2020, 2025)  # adjust as needed


# =============================================================================
# Helper functions
# =============================================================================


def get_thredds_urls(variable: str, years: range) -> list[str]:
    """
    Generate Thredds URLs for a variable across years/months.
    
    Pattern: .../BRAN2023/daily/ocean_temp_2024_01.nc
    """
    urls = []
    for year in years:
        for month in range(1, 13):
            url = f"{THREDDS_BASE}/daily/{variable}_{year}_{month:02d}.nc"
            urls.append(url)
    return urls


def get_local_paths(variable: str, years: range, base_dir: str = "/g/data/gb6/BRAN/BRAN2023") -> list[str]:
    """
    Generate local NCI paths for a variable (if running in-situ).
    
    Pattern: .../BRAN2023/daily/ocean_temp_2024_01.nc
    """
    paths = []
    for year in years:
        for month in range(1, 13):
            path = f"{base_dir}/daily/{variable}_{year}_{month:02d}.nc"
            paths.append(path)
    return paths


# =============================================================================
# Phase 1: Virtualize each variable
# =============================================================================


def virtualize_variable_http(variable: str, years: range) -> xr.Dataset:
    """
    Virtualize a single variable from Thredds HTTP URLs.
    
    Returns a virtual xr.Dataset with ManifestArrays.
    """
    from obstore.store import HTTPStore
    from obspec_utils.registry import ObjectStoreRegistry
    from virtualizarr import open_virtual_mfdataset
    from virtualizarr.parsers import HDFParser

    urls = get_thredds_urls(variable, years)
    print(f"Virtualizing {variable}: {len(urls)} files")

    # HTTP store for Thredds (anonymous access)
    http_store = HTTPStore.from_url("https://thredds.nci.org.au")
    
    # Registry maps URL patterns to stores
    registry = ObjectStoreRegistry({r"https://thredds\.nci\.org\.au/.*": http_store})
    
    # Parser for HDF5/NetCDF4 files
    parser = HDFParser()

    vds = open_virtual_mfdataset(
        urls,
        registry=registry,
        parser=parser,
        concat_dim="Time",
        combine="nested",
    )

    print(f"  {variable}: {vds.dims}")
    return vds


def virtualize_variable_local(variable: str, years: range, base_dir: str) -> xr.Dataset:
    """
    Virtualize a single variable from local NCI paths.
    
    Faster than HTTP if running on NCI. URLs will be rewritten to Thredds later.
    """
    from obstore.store import LocalStore
    from obspec_utils.registry import ObjectStoreRegistry
    from virtualizarr import open_virtual_mfdataset
    from virtualizarr.parsers import HDFParser

    paths = get_local_paths(variable, years, base_dir)
    existing = [p for p in paths if Path(p).exists()]
    print(f"Virtualizing {variable}: {len(existing)}/{len(paths)} files exist")

    if not existing:
        raise FileNotFoundError(f"No files found for {variable}")

    # Local filesystem store
    local_store = LocalStore.from_url("file:///")
    
    # Registry for local file:// URLs
    registry = ObjectStoreRegistry({r"file://.*": local_store})
    
    # Parser for HDF5/NetCDF4
    parser = HDFParser()

    # Convert paths to file:// URLs
    file_urls = [f"file://{p}" for p in existing]

    vds = open_virtual_mfdataset(
        file_urls,
        registry=registry,
        parser=parser,
        concat_dim="Time",
        combine="nested",
    )

    print(f"  {variable}: {vds.dims}")
    return vds


def rewrite_paths_to_thredds(vds: xr.Dataset, base_dir: str) -> xr.Dataset:
    """
    Rewrite local NCI paths to Thredds URLs.
    """
    def local_to_thredds(path: str) -> str:
        # file:///g/data/gb6/BRAN/BRAN2023/var/file.nc -> https://thredds.nci.org.au/.../var/file.nc
        # Remove file:// prefix if present
        if path.startswith("file://"):
            path = path[7:]
        relative = path.replace(base_dir, "").lstrip("/")
        return f"{THREDDS_BASE}/{relative}"

    return vds.virtualize.rename_paths(local_to_thredds)


# =============================================================================
# Phase 2: Merge variables and write to Icechunk
# =============================================================================


def create_icechunk_repo(create_new: bool = True):
    """
    Create or open Icechunk repository on Pawsey S3.
    
    Uses s3_storage() for the repository location.
    Uses http_store() + VirtualChunkContainer for accessing virtual chunk refs.
    
    Set environment variables before calling:
        AWS_ACCESS_KEY_ID
        AWS_SECRET_ACCESS_KEY
        (or pass credentials explicitly)
    """
    import icechunk

    # Storage for the Icechunk repository itself (on Pawsey)
    # Use from_env=True to read AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
    storage = icechunk.s3_storage(
        bucket=PAWSEY_CONFIG["bucket"],
        prefix=PAWSEY_CONFIG["prefix"],
        endpoint_url=PAWSEY_CONFIG["endpoint_url"],
        region=PAWSEY_CONFIG["region"] or None,
        from_env=True,  # Read credentials from environment
        force_path_style=True,  # Often needed for S3-compatible stores
    )

    # Configure how Icechunk accesses the virtual chunk references (on NCI Thredds)
    config = icechunk.RepositoryConfig.default()
    
    # HTTP store config for reading chunks from Thredds
    http_store_config = icechunk.http_store()
    
    container = icechunk.VirtualChunkContainer(
        url_prefix="https://thredds.nci.org.au/",
        store=http_store_config,
    )
    config.set_virtual_chunk_container(container)

    # Create or open the repository
    if create_new:
        repo = icechunk.Repository.create(
            storage=storage,
            config=config,
        )
    else:
        repo = icechunk.Repository.open(
            storage=storage,
            config=config,
        )

    return repo


def merge_and_write_to_icechunk(
    virtual_datasets: dict[str, xr.Dataset],
    commit_message: str = "BRAN2023 virtualization",
):
    """
    Merge virtual datasets and write to Icechunk.
    """
    # Merge all variables into one dataset
    # Since they share dimensions, xr.merge should work
    print("Merging virtual datasets...")
    combined = xr.merge(list(virtual_datasets.values()))
    print(f"Combined dataset: {combined.dims}")
    print(f"Variables: {list(combined.data_vars)}")

    # Create Icechunk repo
    repo = create_icechunk_repo(create_new=True)
    
    print(f"Creating Icechunk store at s3://{PAWSEY_CONFIG['bucket']}/{PAWSEY_CONFIG['prefix']}")
    
    # Get a writable session on the main branch
    session = repo.writable_session("main")

    # Write virtual refs using session.store
    print("Writing to Icechunk...")
    combined.virtualize.to_icechunk(session.store)

    # Commit the session
    snapshot_id = session.commit(commit_message)
    print(f"Committed snapshot: {snapshot_id}")

    return snapshot_id


# =============================================================================
# Phase 3: Read back and verify
# =============================================================================


def open_icechunk_store() -> xr.Dataset:
    """
    Open the Icechunk store for reading.
    """
    repo = create_icechunk_repo(create_new=False)
    session = repo.readonly_session("main")
    ds = xr.open_zarr(session.store, consolidated=False)
    return ds


def verify_store():
    """
    Quick verification that the store works.
    """
    ds = open_icechunk_store()
    print("Opened Icechunk store:")
    print(ds)

    # Try loading a small slice
    if "temp" in ds:
        sample = ds.temp.isel(Time=0, st_ocean=0, yt_ocean=slice(0, 10), xt_ocean=slice(0, 10))
        print(f"\nSample values:\n{sample.values}")
    elif len(ds.data_vars) > 0:
        var_name = list(ds.data_vars)[0]
        print(f"\nFirst variable: {var_name}")
        var = ds[var_name]
        # Try to get a small slice
        slices = {dim: slice(0, min(5, ds.sizes[dim])) for dim in var.dims}
        sample = var.isel(**slices)
        print(f"Sample shape: {sample.shape}")
        print(f"Sample values:\n{sample.values}")


# =============================================================================
# Main workflow
# =============================================================================


def create_local_icechunk_repo(path: str, create_new: bool = True):
    """
    Create or open Icechunk repository on local filesystem.
    
    Useful for testing before deploying to Pawsey.
    """
    import icechunk
    import shutil

    # Ensure parent directory exists
    Path(path).parent.mkdir(parents=True, exist_ok=True)

    # Local filesystem storage
    storage = icechunk.local_filesystem_storage(path)

    # Configure how Icechunk accesses the virtual chunk references
    config = icechunk.RepositoryConfig.default()
    
    # HTTP store config for reading chunks from Thredds
    http_store_config = icechunk.http_store()
    
    container = icechunk.VirtualChunkContainer(
        url_prefix="https://thredds.nci.org.au/",
        store=http_store_config,
    )
    config.set_virtual_chunk_container(container)

    if create_new:
        # Clean up if exists
        if Path(path).exists():
            shutil.rmtree(path)
        repo = icechunk.Repository.create(storage=storage, config=config)
    else:
        repo = icechunk.Repository.open(storage=storage, config=config)

    return repo


def test_single_variable_local(
    variable: str = "ocean_temp",
    output_path: str = "/tmp/test_bran2023.icechunk",
    years: range = range(2024, 2025),
):
    """
    Test virtualization of a single variable to local Icechunk store.
    
    This tests the full pipeline without needing Pawsey credentials.
    """
    print(f"Testing virtualization of {variable} to local store")
    print(f"Years: {list(years)}")
    
    # Virtualize from Thredds
    vds = virtualize_variable_http(variable, years)
    print(f"\nVirtual dataset:\n{vds}")
    
    # Create local Icechunk repo
    repo = create_local_icechunk_repo(output_path, create_new=True)
    session = repo.writable_session("main")
    
    # Write using session.store
    print(f"\nWriting to {output_path}...")
    vds.virtualize.to_icechunk(session.store)
    
    snapshot_id = session.commit(f"Test {variable}")
    print(f"Committed: {snapshot_id}")
    
    # Read back
    print("\nReading back...")
    repo = create_local_icechunk_repo(output_path, create_new=False)
    session = repo.readonly_session("main")
    ds = xr.open_zarr(session.store, consolidated=False)
    
    print(f"Reopened dataset:\n{ds}")
    
    # Try loading actual data
    print("\nTrying to load sample data from Thredds...")
    var_name = list(ds.data_vars)[0]
    var = ds[var_name]
    slices = {dim: 0 for dim in var.dims}
    slices[var.dims[-1]] = slice(0, 5)  # Small slice on last dim
    sample = var.isel(**slices)
    print(f"Sample values: {sample.values}")
    
    return ds


def run_full_workflow(use_local: bool = False, base_dir: str = "/g/data/gb6/BRAN/BRAN2023"):
    """
    Run the full virtualization workflow.
    
    Args:
        use_local: If True, read from local NCI paths (faster on NCI).
                   If False, read from Thredds HTTP (works anywhere).
        base_dir: Local base directory (only used if use_local=True)
    """
    virtual_datasets = {}

    for var in VARIABLES:
        try:
            if use_local:
                vds = virtualize_variable_local(var, YEARS, base_dir)
                vds = rewrite_paths_to_thredds(vds, base_dir)
            else:
                vds = virtualize_variable_http(var, YEARS)
            
            virtual_datasets[var] = vds
        except Exception as e:
            print(f"  ERROR virtualizing {var}: {e}")
            continue

    if virtual_datasets:
        merge_and_write_to_icechunk(virtual_datasets)
        verify_store()
    else:
        print("No datasets virtualized successfully")


def run_single_variable(variable: str, use_local: bool = False):
    """
    Test workflow with a single variable.
    """
    if use_local:
        vds = virtualize_variable_local(variable, YEARS, "/g/data/gb6/BRAN/BRAN2023")
        vds = rewrite_paths_to_thredds(vds, "/g/data/gb6/BRAN/BRAN2023")
    else:
        vds = virtualize_variable_http(variable, YEARS)

    print(vds)
    return vds


if __name__ == "__main__":
    # ==========================================================================
    # Start with local test (no Pawsey credentials needed)
    # ==========================================================================
    # test_single_variable_local("ocean_temp", "/tmp/test_bran.icechunk", range(2024, 2025))

    # ==========================================================================
    # Test single variable virtualization only (no Icechunk write)
    # ==========================================================================
    # vds = run_single_variable("ocean_temp", use_local=False)

    # ==========================================================================
    # Full workflow to Pawsey (requires credentials)
    # ==========================================================================
    # run_full_workflow(use_local=True)   # on NCI with local file access
    # run_full_workflow(use_local=False)  # anywhere via Thredds

    print("Edit configuration and uncomment a workflow to run")
