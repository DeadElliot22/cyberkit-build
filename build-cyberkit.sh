#!/bin/bash
# Release build of CyberKit for iOS arm64, run from the CyberKit checkout. Appends to build.log.
# iOS 13.0 deployment target, as in the official iOS 13 build (minos 13.0): CyberKit compiles
# iOS-13-only code (e.g. UIScene app-state tracking) only when __IPHONE_OS_VERSION_MIN_REQUIRED >= 130000;
# with the project default (12.0) every web view thinks the app is in the background and stops painting.
# Warnings are not errors: Xcode 16.4 clang adds warnings this WebKit predates, and makes a few
# diagnostics errors by default that Xcode 15 only warned about; those are downgraded to warnings
# (appended to WebKit's own WARNING_CFLAGS). OS_LOG_FORMAT_WARNINGS is Apple's switch in
# <os/trace_base.h> that makes os_log format mismatches warnings instead of errors (clang 17 now
# flags e.g. %hhu with a scoped enum in WebKit's RELEASE_LOGs). None of this changes generated code.
# Xcode 16 starts dependent targets
# before a framework's headers are copied (the "Copy Headers" phase is delayed by script phases),
# so a step that fails only with missing headers of CyberKit's own frameworks is retried; it is incremental, so a retry
# costs nothing already built. Any other error stops the build.
set +e
build() {
  xcodebuild -workspace CyberKit.xcworkspace -scheme "$1" -configuration Release -destination generic/platform=iOS \
    -sdk iphoneos17.2 -UseSanitizedBuildSystemEnvironment=YES \
    OBJROOT="$PWD/CyberKitBuild" SYMROOT="$PWD/CyberKitBuild" SHARED_PRECOMPS_DIR="$PWD/CyberKitBuild/PrecompiledHeaders" \
    SDKROOT=iphoneos17.2 IPHONEOS_DEPLOYMENT_TARGET=13.0 ARCHS=arm64 ONLY_ACTIVE_ARCH=NO SUPPORTS_TEXT_BASED_API=NO GCC_TREAT_WARNINGS_AS_ERRORS=NO \
    WARNING_CFLAGS='$(inherited) -Wno-error=missing-template-arg-list-after-template-kw -Wno-error=enum-constexpr-conversion -Wno-error=incompatible-function-pointer-types -Wno-error=int-conversion -Wno-error=c++11-narrowing-const-reference -Wno-error=implicit-function-declaration -Wno-error=implicit-int -DOS_LOG_FORMAT_WARNINGS' \
    CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY= >> build.log 2>&1
}
# The iOS destination is explicit: Xcode otherwise picks "My Mac" for some schemes/orderings, and
# SDKROOT alone does not override that. Xcode 16.4 is used because its iOS 18.5 platform
# is the one installed on the runner image (Xcode 16.0 rejects iOS destinations there). The SDK is
# the verified iOS 17.2 one the workflow registers in that platform, selected by name.
for scheme in "Everything up to CyberKit"; do
  for attempt in 1 2 3 4; do
    start=$(wc -l < build.log)
    echo "=== $scheme, attempt $attempt" >> build.log
    build "$scheme" && break
    [ -f stopped ] && exit 1   # the workflow stopped xcodebuild at the end of its time slice
    errors=$(sed -n "$((start + 1)),\$p" build.log | grep -E ' error: ')
    if [ "$attempt" = 4 ] || [ -z "$errors" ] || echo "$errors" | grep -vqE "fatal error: '(CyberScriptCore|CyberCore|CyberKit|CyberKitLegacy|WebGPU|wtf|bmalloc|pal|JavaScriptCore|WebCore|WebKit)/[^']+' file not found"; then
      echo "=== $scheme failed (not a header-ordering error, or out of retries)" >> build.log
      exit 1
    fi
    echo "=== $scheme: only missing-header errors, retrying" >> build.log
  done
done
exit 0
