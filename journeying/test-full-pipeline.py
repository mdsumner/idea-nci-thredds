import warnings
warnings.filterwarnings("ignore", message="Numcodecs codecs are not in the Zarr version 3 specification*")

from obstore.store import HTTPStore
from obspec_utils.registry import ObjectStoreRegistry
from virtualizarr import open_virtual_dataset
from virtualizarr.parsers import HDFParser
import icechunk
import xarray as xr
import shutil

# 1. Virtualize
url = "https://thredds.nci.org.au/thredds/fileServer/gb6/BRAN/BRAN2023/daily/ocean_temp_2024_01.nc"
print(f"Virtualizing: {url}")

http_store = HTTPStore.from_url("https://thredds.nci.org.au")
registry = ObjectStoreRegistry({"https://thredds.nci.org.au": http_store})
parser = HDFParser()

vds = open_virtual_dataset(url, registry=registry, parser=parser)
print(f"Virtual dataset: {vds.dims}")

# 2. Write to local Icechunk
path = "/tmp/test_bran.icechunk"
shutil.rmtree(path, ignore_errors=True)

storage = icechunk.local_filesystem_storage(path)
config = icechunk.RepositoryConfig.default()
container = icechunk.VirtualChunkContainer(
    url_prefix="https://thredds.nci.org.au/",
    store=icechunk.http_store(),
)
config.set_virtual_chunk_container(container)

repo = icechunk.Repository.create(storage=storage, config=config)
session = repo.writable_session("main")

print("Writing to Icechunk...")
vds.virtualize.to_icechunk(session.store)
snapshot_id = session.commit("Test ocean_temp January 2024")
print(f"Committed: {snapshot_id}")


#3.  After the commit, reopen with config
print("\nReading back...")
repo = icechunk.Repository.open(storage=storage, config=config)
session = repo.readonly_session("main")
ds = xr.open_zarr(session.store, consolidated=False)
print(ds)

sample = ds.temp.isel(Time=0, st_ocean=0, yt_ocean=slice(0,5), xt_ocean=slice(0,5))
print(f"Sample values:\n{sample.values}")
