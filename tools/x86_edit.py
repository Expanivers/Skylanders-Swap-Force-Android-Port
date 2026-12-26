"""One-off: an x86_64 build of the Android app for the emulator (build_native.ps1 -Abi x86_64, gradlew -PtestAbi=x86_64)."""
def edit(path, *subs):
    s = open(path, encoding="utf-8-sig", newline="").read()
    crlf = "\r\n" in s
    s = s.replace("\r\n", "\n")
    for a, b in subs:
        assert s.count(a) == 1, (path, s.count(a), a[:60])
        s = s.replace(a, b)
    open(path, "w", encoding="utf-8", newline="").write(s.replace("\n", "\r\n") if crlf else s)

edit("C:/SwapPort/swap/CMakeLists.txt",
     ("if(ANDROID)\n  include(FetchContent)\n", "if(ANDROID AND CMAKE_ANDROID_ARCH_ABI STREQUAL \"arm64-v8a\")  # custom Adreno drivers; not in the emulator build\n  include(FetchContent)\n"))
edit("C:/SwapPort/swap/android/app/build.gradle",
     ("        ndk { abiFilters 'arm64-v8a' }\n", "        ndk { abiFilters project.findProperty('testAbi') ?: 'arm64-v8a' }  // -PtestAbi=x86_64: for the emulator\n"),
     ("    sourceSets.main.jniLibs.srcDirs = ['libs']\n", "    sourceSets.main.jniLibs.srcDirs = [project.hasProperty('testAbi') ? 'libs-test' : 'libs']\n"))
edit("C:/SwapPort/swap/android/build_native.ps1",
     ("    [string]$Cpu = 'generic'\n)", "    [string]$Cpu = 'generic',\n    [ValidateSet('arm64-v8a', 'x86_64')][string]$Abi = 'arm64-v8a'  # x86_64: emulator test build, to app\\libs-test\n)"),
     ("    New-Item -ItemType Directory -Force -Path $Out | Out-Null\n", "    if ($Abi -ne 'arm64-v8a') { $folder = \"game-$Abi\" }\n    New-Item -ItemType Directory -Force -Path $Out | Out-Null\n"),
     ("'-DANDROID_ABI=arm64-v8a'", "\"-DANDROID_ABI=$Abi\""),
     ("aarch64-linux-android\\libc++_shared.so'", "' + $(if ($Abi -eq 'x86_64') { 'x86_64' } else { 'aarch64' }) + '-linux-android\\libc++_shared.so'"),
     ("    foreach ($hook in 'main_hook',", "    if ($Abi -eq 'arm64-v8a') { foreach ($hook in 'main_hook',"),
     ("        $copies += Find-Library $deps \"lib$hook.so\"\n    }\n", "        $copies += Find-Library $deps \"lib$hook.so\"\n    } }\n"),
     ("'app\\libs\\arm64-v8a'", "$(if ($Abi -eq 'arm64-v8a') { 'app\\libs\\arm64-v8a' } else { \"app\\libs-test\\$Abi\" })"))
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
if "ADRENOTOOLS_DRIVER_CUSTOM 0" not in t:
    a = 'patch(R + "gfx/vulkan/draw.cpp",'
    t = t.replace(a, '''# the emulator build (x86_64) has no libadrenotools
patch(R + "gfx/vulkan/android_driver.cpp",
      ("#include <adrenotools/driver.h>\\n",
       "#ifdef __aarch64__\\n#include <adrenotools/driver.h>\\n#else\\n#define ADRENOTOOLS_DRIVER_CUSTOM 0\\n"
       "#define adrenotools_open_libvulkan(...) (static_cast<void*>(nullptr))\\n#endif\\n"))
''' + a, 1)
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
