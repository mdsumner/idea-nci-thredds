
# idea-nci-thredds

<!-- badges: start -->
<!-- badges: end -->

The goal of idea-nci-thredds is to ...

Run this with 

```
#--security-opt seccomp=unconfined   ## this is for GDAL to work with netcdf in the container (my sanity test)
docker run --rm -ti \
       --security-opt seccomp=unconfined \
       -v idea-nci-thredds/:/idea-nci-thredds \
       ghcr.io/hypertidy/gdal-r-python:latest bash

export AWS_ACCESS_KEY_ID=
export AWS_SECRET_ACCESS_KEY=
export AWS_ENDPOINT_URL=https://projects.pawsey.org.au
export PAWSEY_BUCKET=idea-nci-thredds

uv pip install --system --break-system-packages --no-cache "virtualizarr[hdf,icechunk]" xarray obstore boto3 requests

## url check test
## gdalinfo /vsicurl/https://thredds.nci.org.au/thredds/fileServer/gb6/BRAN/BRAN2023/daily/ocean_temp_2024_01.nc

cd /idea-nci-thredds/

```

Run `virtualizarr_icechunk.py` and read the `virtualizarr-icechunk-guide.md`. 


