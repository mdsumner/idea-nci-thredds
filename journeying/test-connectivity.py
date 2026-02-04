"""
Test connectivity before running full BRAN2023 workflow.

Run this first to verify:
  1. Pawsey S3 credentials work
  2. Thredds HTTP access works
  3. VirtualiZarr can read a single file
  4. Icechunk can write to Pawsey
"""

import os


def test_thredds_access():
    """Test that we can fetch from NCI Thredds."""
    import requests

    # Pick a known file - adjust path as needed
    test_url = "https://thredds.nci.org.au/thredds/fileServer/gb6/BRAN/BRAN2023/daily/ocean_temp_2024_01.nc"
  
    print(f"Testing Thredds access: {test_url}")
    
    # Just fetch the first 1KB to check access
    headers = {"Range": "bytes=0-1023"}
    resp = requests.get(test_url, headers=headers, timeout=30)
    
    if resp.status_code in (200, 206):
        print(f"  ✓ Thredds accessible (got {len(resp.content)} bytes)")
        return True
    else:
        print(f"  ✗ Failed: HTTP {resp.status_code}")
        return False


def test_pawsey_s3():
    """Test Pawsey S3 credentials and bucket access."""
    import boto3
    from botocore.config import Config

    endpoint = os.environ.get("AWS_ENDPOINT_URL", "https://projects.pawsey.org.au")
    bucket = os.environ.get("PAWSEY_BUCKET", "your-bucket-name")

    print(f"Testing Pawsey S3: {endpoint}")
    print(f"  Bucket: {bucket}")

    # Check for credentials
    if not os.environ.get("AWS_ACCESS_KEY_ID"):
        print("  ✗ AWS_ACCESS_KEY_ID not set")
        return False

    try:
        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            config=Config(signature_version="s3v4"),
        )
        
        # Try to list bucket (or head bucket)
        s3.head_bucket(Bucket=bucket)
        print(f"  ✓ Bucket {bucket} accessible")
        return True
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False


def test_virtualizarr_single_file():
    """Test VirtualiZarr can read a single NetCDF from Thredds."""
    from virtualizarr import open_virtual_dataset

    test_url = "https://thredds.nci.org.au/thredds/fileServer/gb6/BRAN/BRAN2023/daily/ocean_temp_2024_01.nc"
    
    print(f"Testing VirtualiZarr on: {test_url}")

    try:
        vds = open_virtual_dataset(test_url, indexes={})
        print(f"  ✓ Virtualized successfully")
        print(f"    Dims: {dict(vds.dims)}")
        print(f"    Vars: {list(vds.data_vars)}")
        return vds
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return None


def test_icechunk_local():
    """Test Icechunk can create a local store."""
    import icechunk
    import xarray as xr
    import numpy as np
    from pathlib import Path

    test_path = Path("/tmp/test_icechunk_store")
    
    print(f"Testing Icechunk local store: {test_path}")

    try:
        # Clean up if exists
        if test_path.exists():
            import shutil
            shutil.rmtree(test_path)

        storage = icechunk.local_store(str(test_path))
        repo = icechunk.Repository.create(storage=storage)
        session = repo.writable_session("main")

        # Write a tiny test array
        ds = xr.Dataset({"test": (["x", "y"], np.random.rand(10, 10))})
        ds.to_zarr(session, mode="w")
        session.commit("test commit")

        # Read back
        session = repo.readonly_session("main")
        ds_read = xr.open_zarr(session)
        
        print(f"  ✓ Local Icechunk works")
        print(f"    Read back: {ds_read}")
        return True
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False


def test_icechunk_pawsey():
    """Test Icechunk can write to Pawsey S3."""
    import icechunk
    import xarray as xr
    import numpy as np

    endpoint = os.environ.get("AWS_ENDPOINT_URL", "https://projects.pawsey.org.au")
    bucket = os.environ.get("PAWSEY_BUCKET", "your-bucket-name")
    prefix = "test_icechunk_connectivity"

    print(f"Testing Icechunk on Pawsey S3: s3://{bucket}/{prefix}")

    try:
        storage = icechunk.s3_store(
            bucket=bucket,
            prefix=prefix,
            endpoint_url=endpoint,
            region="",
        )
        
        repo = icechunk.Repository.create(storage=storage)
        session = repo.writable_session("main")

        # Write a tiny test array
        ds = xr.Dataset({"test": (["x", "y"], np.random.rand(10, 10))})
        ds.to_zarr(session, mode="w")
        snapshot = session.commit("connectivity test")

        print(f"  ✓ Pawsey Icechunk works")
        print(f"    Snapshot: {snapshot}")
        return True
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False


def test_virtual_to_icechunk_local():
    """Test the full virtual → Icechunk pipeline locally."""
    import icechunk
    import xarray as xr
    from pathlib import Path

    print("Testing virtual dataset → local Icechunk")

    # First get a virtual dataset
    vds = test_virtualizarr_single_file()
    if vds is None:
        return False

    test_path = Path("/tmp/test_virtual_icechunk")
    
    try:
        # Clean up
        if test_path.exists():
            import shutil
            shutil.rmtree(test_path)

        # Configure for HTTP virtual refs
        config = icechunk.RepositoryConfig.default()
        container = icechunk.VirtualChunkContainer(
            url_prefix="https://thredds.nci.org.au/",
            store=icechunk.http_store(),
        )
        config.set_virtual_chunk_container(container)

        storage = icechunk.local_store(str(test_path))
        repo = icechunk.Repository.create(storage=storage, config=config)
        session = repo.writable_session("main")

        # Write virtual refs
        vds.virtualize.to_icechunk(session)
        snapshot = session.commit("test virtual refs")

        print(f"  ✓ Virtual refs written to local Icechunk")
        print(f"    Snapshot: {snapshot}")

        # Try reading back
        session = repo.readonly_session("main")
        ds = xr.open_zarr(session, consolidated=False)
        print(f"    Reopened: {list(ds.data_vars)}")

        # Try loading actual data
        if "temp" in ds:
            sample = ds.temp.isel(Time=0, st_ocean=0, yt_ocean=0, xt_ocean=slice(0, 5))
            vals = sample.values
            print(f"    Sample data: {vals}")

        return True
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_all_tests():
    """Run all connectivity tests."""
    print("=" * 60)
    print("BRAN2023 Icechunk Connectivity Tests")
    print("=" * 60)
    print()

    results = {}

    print("1. Thredds HTTP Access")
    print("-" * 40)
    results["thredds"] = test_thredds_access()
    print()

    print("2. Pawsey S3 Access")
    print("-" * 40)
    results["pawsey_s3"] = test_pawsey_s3()
    print()

    print("3. VirtualiZarr Single File")
    print("-" * 40)
    results["virtualizarr"] = test_virtualizarr_single_file() is not None
    print()

    print("4. Icechunk Local Store")
    print("-" * 40)
    results["icechunk_local"] = test_icechunk_local()
    print()

    print("5. Icechunk Pawsey S3")
    print("-" * 40)
    results["icechunk_pawsey"] = test_icechunk_pawsey()
    print()

    print("6. Virtual → Icechunk Pipeline (local)")
    print("-" * 40)
    results["virtual_pipeline"] = test_virtual_to_icechunk_local()
    print()

    # Summary
    print("=" * 60)
    print("Summary")
    print("=" * 60)
    for name, passed in results.items():
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"  {name}: {status}")

    all_passed = all(results.values())
    print()
    if all_passed:
        print("All tests passed! Ready to run full workflow.")
    else:
        print("Some tests failed. Fix issues before running full workflow.")

    return all_passed


if __name__ == "__main__":
    # Set these environment variables before running:
    # export AWS_ACCESS_KEY_ID=your_key
    # export AWS_SECRET_ACCESS_KEY=your_secret
    # export AWS_ENDPOINT_URL=https://projects.pawsey.org.au
    # export PAWSEY_BUCKET=your-bucket-name

    run_all_tests()
