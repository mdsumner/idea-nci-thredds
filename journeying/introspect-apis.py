"""
Introspect VirtualiZarr and Icechunk APIs to verify we're using them correctly.

Run this in your Python environment to check function signatures.
"""

import inspect
from pprint import pprint


def show_signature(obj, name=None):
    """Print signature and docstring excerpt for a callable."""
    name = name or getattr(obj, "__name__", str(obj))
    print(f"\n{'='*60}")
    print(f"{name}")
    print("=" * 60)
    
    try:
        sig = inspect.signature(obj)
        print(f"Signature: {name}{sig}")
    except (ValueError, TypeError) as e:
        print(f"Signature: (could not inspect: {e})")
    
    doc = getattr(obj, "__doc__", None)
    if doc:
        # First 500 chars of docstring
        doc_excerpt = doc.strip()[:500]
        if len(doc.strip()) > 500:
            doc_excerpt += "..."
        print(f"\nDocstring:\n{doc_excerpt}")


def show_class_methods(cls, prefix=""):
    """List public methods of a class."""
    print(f"\n{prefix}Methods of {cls.__name__}:")
    for name in sorted(dir(cls)):
        if not name.startswith("_"):
            attr = getattr(cls, name, None)
            if callable(attr):
                try:
                    sig = inspect.signature(attr)
                    print(f"  {name}{sig}")
                except (ValueError, TypeError):
                    print(f"  {name}(...)")


def introspect_virtualizarr():
    """Check VirtualiZarr API."""
    print("\n" + "#" * 60)
    print("# VIRTUALIZARR")
    print("#" * 60)

    try:
        import virtualizarr
        print(f"Version: {getattr(virtualizarr, '__version__', 'unknown')}")
    except ImportError as e:
        print(f"Could not import virtualizarr: {e}")
        return

    # Top-level functions
    print("\n--- Top-level exports ---")
    print(f"Available: {[x for x in dir(virtualizarr) if not x.startswith('_')]}")

    # open_virtual_dataset
    try:
        from virtualizarr import open_virtual_dataset
        show_signature(open_virtual_dataset)
    except ImportError:
        print("open_virtual_dataset not found at top level")

    # open_virtual_mfdataset
    try:
        from virtualizarr import open_virtual_mfdataset
        show_signature(open_virtual_mfdataset)
    except ImportError:
        print("open_virtual_mfdataset not found - may be experimental or renamed")

    # Parsers
    print("\n--- Parsers ---")
    try:
        from virtualizarr import parsers
        print(f"Available parsers: {[x for x in dir(parsers) if not x.startswith('_')]}")
        
        from virtualizarr.parsers import HDFParser
        show_signature(HDFParser)
    except ImportError as e:
        print(f"Parsers module: {e}")

    # Registry
    print("\n--- Registry ---")
    try:
        from virtualizarr.registry import ObjectStoreRegistry
        show_signature(ObjectStoreRegistry)
    except ImportError as e:
        print(f"ObjectStoreRegistry: {e}")

    # Dataset accessor (.virtualize)
    print("\n--- Dataset accessor ---")
    try:
        from virtualizarr.accessor import VirtualiZarrDatasetAccessor
        show_class_methods(VirtualiZarrDatasetAccessor)
    except ImportError:
        try:
            # Alternative location
            from virtualizarr.xarray import VirtualiZarrDatasetAccessor
            show_class_methods(VirtualiZarrDatasetAccessor)
        except ImportError as e:
            print(f"Could not find accessor class: {e}")

    # Check for to_icechunk specifically
    print("\n--- to_icechunk method ---")
    try:
        from virtualizarr.accessor import VirtualiZarrDatasetAccessor
        if hasattr(VirtualiZarrDatasetAccessor, "to_icechunk"):
            show_signature(VirtualiZarrDatasetAccessor.to_icechunk)
        else:
            print("to_icechunk not found on accessor")
            print(f"Available methods: {[m for m in dir(VirtualiZarrDatasetAccessor) if not m.startswith('_')]}")
    except Exception as e:
        print(f"Error: {e}")


def introspect_icechunk():
    """Check Icechunk API."""
    print("\n" + "#" * 60)
    print("# ICECHUNK")
    print("#" * 60)

    try:
        import icechunk
        print(f"Version: {getattr(icechunk, '__version__', 'unknown')}")
    except ImportError as e:
        print(f"Could not import icechunk: {e}")
        return

    # Top-level exports
    print("\n--- Top-level exports ---")
    exports = [x for x in dir(icechunk) if not x.startswith("_")]
    print(f"Available: {exports}")

    # Storage configs
    print("\n--- Storage functions ---")
    for name in ["s3_store", "local_store", "http_store", "StorageConfig"]:
        if hasattr(icechunk, name):
            show_signature(getattr(icechunk, name), name)
        else:
            print(f"{name}: NOT FOUND")

    # Repository
    print("\n--- Repository ---")
    try:
        if hasattr(icechunk, "Repository"):
            repo_cls = icechunk.Repository
            show_class_methods(repo_cls)
            
            # Check create/open methods
            for method in ["create", "open", "open_or_create"]:
                if hasattr(repo_cls, method):
                    show_signature(getattr(repo_cls, method), f"Repository.{method}")
        else:
            print("Repository class not found")
            # Maybe it's IcechunkStore?
            if hasattr(icechunk, "IcechunkStore"):
                print("Found IcechunkStore instead")
                show_class_methods(icechunk.IcechunkStore)
    except Exception as e:
        print(f"Error inspecting Repository: {e}")

    # RepositoryConfig
    print("\n--- RepositoryConfig ---")
    try:
        if hasattr(icechunk, "RepositoryConfig"):
            show_class_methods(icechunk.RepositoryConfig)
        else:
            print("RepositoryConfig not found - checking alternatives")
            for name in ["StoreConfig", "Config"]:
                if hasattr(icechunk, name):
                    print(f"Found {name}")
                    show_class_methods(getattr(icechunk, name))
    except Exception as e:
        print(f"Error: {e}")

    # VirtualChunkContainer
    print("\n--- VirtualChunkContainer ---")
    try:
        if hasattr(icechunk, "VirtualChunkContainer"):
            show_signature(icechunk.VirtualChunkContainer)
        else:
            print("VirtualChunkContainer not found")
            # Check for alternatives
            for name in exports:
                if "virtual" in name.lower() or "chunk" in name.lower():
                    print(f"  Possible alternative: {name}")
    except Exception as e:
        print(f"Error: {e}")


def introspect_obstore():
    """Check obstore API."""
    print("\n" + "#" * 60)
    print("# OBSTORE")
    print("#" * 60)

    try:
        import obstore
        print(f"Version: {getattr(obstore, '__version__', 'unknown')}")
    except ImportError as e:
        print(f"Could not import obstore: {e}")
        return

    print("\n--- Top-level exports ---")
    exports = [x for x in dir(obstore) if not x.startswith("_")]
    print(f"Available: {exports}")

    # Store creation
    print("\n--- obstore.store ---")
    try:
        from obstore import store
        store_exports = [x for x in dir(store) if not x.startswith("_")]
        print(f"Available: {store_exports}")

        # HTTPStore
        if hasattr(store, "HTTPStore"):
            print("\nHTTPStore methods:")
            show_class_methods(store.HTTPStore)
        
        # from_url
        if hasattr(store, "from_url"):
            show_signature(store.from_url)
    except Exception as e:
        print(f"Error: {e}")


def quick_test_virtual_dataset():
    """Try creating a minimal virtual dataset to see what methods are available."""
    print("\n" + "#" * 60)
    print("# QUICK TEST: Virtual Dataset Methods")
    print("#" * 60)

    try:
        from virtualizarr import open_virtual_dataset
        import xarray as xr

        # Create a tiny test netcdf
        import tempfile
        import numpy as np
        
        with tempfile.NamedTemporaryFile(suffix=".nc", delete=False) as f:
            test_path = f.name
        
        ds = xr.Dataset({"temp": (["x", "y"], np.random.rand(10, 10).astype("float32"))})
        ds.to_netcdf(test_path)

        # Open as virtual
        vds = open_virtual_dataset(test_path, indexes={})
        
        print(f"\nVirtual dataset type: {type(vds)}")
        print(f"\nDataset methods/attrs containing 'virtual':")
        for attr in dir(vds):
            if "virtual" in attr.lower() or attr in ["vz", "virtualize"]:
                print(f"  {attr}: {type(getattr(vds, attr, None))}")

        # Check the accessor
        if hasattr(vds, "virtualize"):
            print(f"\nvds.virtualize type: {type(vds.virtualize)}")
            print(f"vds.virtualize methods: {[m for m in dir(vds.virtualize) if not m.startswith('_')]}")
        
        if hasattr(vds, "vz"):
            print(f"\nvds.vz type: {type(vds.vz)}")
            print(f"vds.vz methods: {[m for m in dir(vds.vz) if not m.startswith('_')]}")

        # Cleanup
        import os
        os.unlink(test_path)

    except Exception as e:
        print(f"Error in quick test: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    introspect_virtualizarr()
    introspect_icechunk()
    introspect_obstore()
    quick_test_virtual_dataset()

