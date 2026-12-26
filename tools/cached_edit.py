"""One-off: the emulator build uploads through host-cached memory."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
if "guest's mapping is cached" not in t:
    a = '''    patch(p, (old, '"Skylanders SWAP Force"'),'''
    assert t.count(a) == 1
    t = t.replace(a, '''    patch(p, ("  Buffer b;\\n  b.size = std::max<VkDeviceSize>(size, 16);\\n",
              "#if defined(__ANDROID__) && defined(__x86_64__)\\n"
              "  // Android emulator: the guest's mapping is cached while the host GPU reads uncached memory past the\\n"
              "  // CPU caches: uploads lost cache lines. Cached types are snooped by the GPU. (Phones are arm64.)\\n"
              "  if (flags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT) preferred |= VK_MEMORY_PROPERTY_HOST_CACHED_BIT;\\n"
              "#endif\\n"
              "  Buffer b;\\n  b.size = std::max<VkDeviceSize>(size, 16);\\n"),
          (old, '"Skylanders SWAP Force"'),''')
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
