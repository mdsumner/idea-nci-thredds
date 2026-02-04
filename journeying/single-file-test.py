import warnings
warnings.filterwarnings("ignore", message="Numcodecs codecs are not in the Zarr version 3 specification*", category=UserWarning)

from obstore.store import HTTPStore
from obspec_utils.registry import ObjectStoreRegistry
from virtualizarr import open_virtual_dataset
from virtualizarr.parsers import HDFParser

url = "https://thredds.nci.org.au/thredds/fileServer/gb6/BRAN/BRAN2023/daily/ocean_temp_2024_01.nc"
print(f"Testing: {url}")

http_store = HTTPStore.from_url("https://thredds.nci.org.au")
parser = HDFParser()

# Try with plain URL prefix instead of regex
registry = ObjectStoreRegistry({"https://thredds.nci.org.au": http_store})

vds = open_virtual_dataset(url, registry=registry, parser=parser)
print(vds)
