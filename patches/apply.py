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
# which the build disables (SUPPORTS_TEXT_BASED_API=NO), so write an empty list. (Listing the
# installed headers instead fails WTF's --relative-to check.)
patch('Source/WTF/Scripts/generate-tapi-filelist.py',
      "except IsADirectoryError:\n",
      "except FileNotFoundError:\n"
      "    json.dump(filelist, sys.stdout, indent=4)   # nothing consumes it: installapi is off\n"
      "    sys.exit(0)\n"
      "except IsADirectoryError:\n")

# Xcode 16 schedules CyberKit's XPC service targets before JavaScriptCore has built or copied any
# headers (a dependency it doesn't see), so XPCServiceMain.mm fails on <CyberScriptCore/...>.
# Build the scheme's targets one after another in their listed (dependency) order instead;
# each target still compiles its own files in parallel.
patch('CyberKit.xcworkspace/xcshareddata/xcschemes/Everything up to CyberKit.xcscheme',
      'parallelizeBuildables = "YES"', 'parallelizeBuildables = "NO"')

# iOS SDKs from 17.4 on ship <xpc/xpc.h>, and <os/log.h> -> <os/trace.h> pulls it in, so WTF's
# fallback XPC declarations (written for older public iOS SDKs) clash with the real ones. Take the
# same path as public-SDK macOS builds: include the real header, keep WTF's SPI declarations below.
patch('Source/WTF/wtf/spi/darwin/XPCSPI.h',
      '#if PLATFORM(MAC) || USE(APPLE_INTERNAL_SDK)\n#include <xpc/xpc.h>\n',
      '#if PLATFORM(MAC) || USE(APPLE_INTERNAL_SDK) || __has_include(<xpc/xpc.h>)\n#include <xpc/xpc.h>\n')
