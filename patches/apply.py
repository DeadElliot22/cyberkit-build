"""Source fixes applied to CyberKit v0.0.9 alpha before building with Xcode 16.
Run from the CyberKit checkout. Each fix must apply exactly once, or the build stops."""
import sys

def patch(path, old, new):
    s = open(path).read()
    if s.count(old) != 1:
        sys.exit(f"patch failed: {path}: expected 1 match, found {s.count(old)}")
    open(path, 'w').write(s.replace(old, new))
    print("patched", path)

# Xcode 16 no longer writes all-product-headers.yaml (traditional headermaps are gone), which
# crashed WTF/bmalloc's "Generate TAPI filelist" phase. Its output only feeds tapi installapi,
# which the build disables (SUPPORTS_TEXT_BASED_API=NO); list the installed headers instead.
patch('Source/WTF/Scripts/generate-tapi-filelist.py',
      "except IsADirectoryError:\n",
      "except (IsADirectoryError, FileNotFoundError):\n"
      "    if not os.path.isdir(opts.source_headers):\n"
      "        opts.source_headers = opts.install_dir if os.path.isdir(opts.install_dir) else '/var/empty'\n")
