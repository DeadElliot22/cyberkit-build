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


def patch_all(path, old, new, expected):
    s = open(path).read()
    if s.count(old) != expected:
        sys.exit(f"patch failed: {path}: expected {expected} matches, found {s.count(old)}")
    open(path, 'w').write(s.replace(old, new))
    print("patched", path, f"({expected}x)")


# Newer iOS SDKs (18.5) have no <readline/...>; the 17.2 SDK does, and then this is a no-op. Only
# the jsc command-line shell uses it, for line editing; build it without when headers are absent.
patch_all('Source/CyberScriptCore/jsc.cpp', '#if HAVE(READLINE)',
          '#if HAVE(READLINE) && __has_include(<readline/readline.h>)', 2)

# Without readline the two tools that link /usr/lib/libedit.dylib would fail to link against an
# SDK that lacks it; drop it from their link phases in that case (nothing else references it).
import os, subprocess
sdk = os.environ.get('CK_SDK') or os.environ.get('TEST_SDK') or \
    subprocess.run(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], capture_output=True, text=True).stdout.strip()
if not os.path.exists(os.path.join(sdk, 'usr/lib/libedit.tbd')):
    pbx = 'Source/CyberScriptCore/CyberScriptCore.xcodeproj/project.pbxproj'
    patch(pbx, '\t\t\t\t651122FE14046A4C002B101D /* libedit.dylib in Frameworks */,\n', '')
    patch(pbx, '\t\t\t\t5D5D8AD10E0D0EBE00F9C692 /* libedit.dylib in Frameworks */,\n', '')
else:
    print("SDK has libedit; leaving jsc's link phase alone")

# libwebrtc weak-links libSystem with "-weak_library /usr/lib/libSystem.B.dylib" (so it still loads
# on older iOS). That file is not on disk on macOS 11+, and Xcode 16 checks build inputs exist, so
# point the flag at the SDK's stub for the same library; the weak linking is unchanged.
patch_all('Source/ThirdParty/libwebrtc/libwebrtc.xcodeproj/project.pbxproj',
          '\t\t\t\t\t/usr/lib/libSystem.B.dylib,\n',
          '\t\t\t\t\t"$(SDKROOT)/usr/lib/libSystem.B.tbd",\n', 7)

# Xcode 16.4's clang is the first with __builtin_get_vtable_pointer, and WTF's path for it rejects
# classes without virtual methods (used with WebCore's GPU* wrappers). Xcode 15's clang lacked the
# builtin, so the original build used WTF's fallback (a plain vtable-pointer load on arm64); use it.
patch('Source/WTF/wtf/PointerPreparations.h',
      '#if COMPILER_HAS_CLANG_BUILTIN(__builtin_get_vtable_pointer)\n',
      '#if 0 // was COMPILER_HAS_CLANG_BUILTIN(__builtin_get_vtable_pointer); see patches/apply.py\n')

# CyberKit links private frameworks through its own TAPI v1-v3 stubs, which list
# archs [x86_64, arm64, ...] with "platform: ios". Xcode 16.4's linker reads x86_64 + ios as the
# iOS *simulator* and refuses them for a device link ("built for 'iOS-simulator'"); Xcode 15's
# accepted them. Drop the simulator-only archs (x86_64, i386) from the iOS stubs; the arm64
# symbol lists are untouched. (v4 stubs name their targets explicitly and are left alone.)
import re, glob


def strip_sim_archs(text):
    out, in_block = [], False
    for line in text.split('\n'):
        m = re.match(r'^(\s*(?:-\s+)?archs:\s*)\[(.*)\]\s*$', line)
        if m:
            archs = [a.strip() for a in m.group(2).split(',') if a.strip() not in ('x86_64', 'i386', '')]
            if not archs:
                sys.exit('stub patch would empty an archs list: ' + line)
            out.append(f"{m.group(1)}[ {', '.join(archs)} ]")
            in_block = False
            continue
        if re.match(r'^\s*archs:\s*$', line):
            in_block = True
            out.append(line)
            continue
        if in_block and re.match(r'^\s*-\s*\S+\s*$', line):
            if line.split('-', 1)[1].strip() in ('x86_64', 'i386'):
                continue
            out.append(line)
            continue
        in_block = False
        out.append(line)
    return '\n'.join(out)


changed = 0
for f in glob.glob('CyberKitLibraries/CyberKitPrivateFrameworkStubs/iOS/**/*.tbd', recursive=True):
    s = open(f).read()
    if s.startswith('--- !tapi-tbd\n'):
        continue
    t = strip_sim_archs(s)
    if t != s:
        open(f, 'w').write(t)
        changed += 1
print(f"patched {changed} iOS private-framework stubs (dropped simulator-only archs)")

# HAVE(NW_PROXY_CONFIG) turns on itself when the SDK has <Network/proxy_config.h>, but the code it
# enables also needs nw_context_t / -[NSURLSession _networkContext], which only Apple's internal
# SDK declares. The original v0.0.9 binary was built without it (no nw_context_add_proxy,
# setProxyConfigData etc. in it), so leave it off as well; it only serves managed-device proxies.
patch('Source/WTF/wtf/PlatformHave.h',
      '#if __has_include(<Network/proxy_config.h>)\n#define HAVE_NW_PROXY_CONFIG 1\n',
      '#if 0 // was __has_include(<Network/proxy_config.h>); see patches/apply.py\n#define HAVE_NW_PROXY_CONFIG 1\n')

# With HAVE(NW_PROXY_CONFIG) off, WKWebsiteDataStore's public proxyConfigurations property has no
# accessors, and clang tries to synthesize them onto the RetainPtr ivar of the same name and fails.
# The original binary has no proxyConfigurations accessors either, so declare the property @dynamic.
patch('Source/CyberKit/UIProcess/API/Cocoa/WKWebsiteDataStore.mm',
      '#endif // HAVE(NW_PROXY_CONFIG)\n',
      '#else\n@dynamic proxyConfigurations; // see patches/apply.py\n#endif // HAVE(NW_PROXY_CONFIG)\n')

# In Release, WebKit links its XPC services with -no_inits (fail if there are static initializers).
# CyberKit added one on purpose: AuxiliaryProcessMain.m's __attribute__((constructor))
# jetsamConfigurator, which sets the helpers' memory limits. The original Debug build never applied
# the check, and the constructor must stay, so turn the check off for the XPC services (it's only a check).
patch('Source/CyberKit/Configurations/BaseXPCService.xcconfig',
      'WK_ERROR_WHEN_LINKING_WITH_STATIC_INITIALIZERS = -Xlinker -no_inits;\n',
      'WK_ERROR_WHEN_LINKING_WITH_STATIC_INITIALIZERS = ; // was -Xlinker -no_inits; see patches/apply.py\n')
