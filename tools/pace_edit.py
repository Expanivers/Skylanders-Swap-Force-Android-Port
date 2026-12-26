"""One-off: present pacer, a vsync clock that matches phones, and WWHD_HITCH_LOG."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
def once(a, b):
    global t
    assert t.count(a) == 1, (t.count(a), a[:100])
    t = t.replace(a, b)
if "present_pacer" not in t:
    once('''          (old, '"Skylanders SWAP Force"'),''', r'''          ("static void present(Screen &s) {\n",
           '#include "present_pacer.h"\nstatic PresentPacer presentPacer;\nstatic void present(Screen &s) {\n'),
          ("  pi.pImageIndices = &index;\n  VkResult pr = ",
           "  pi.pImageIndices = &index;\n  if (&s == &R.tv) presentPacer.stamp(pi, s.swapchain, (int64_t)gx2::picture_interval_ns());\n  VkResult pr = "),
          ('  if (has_extension(des, "VK_KHR_portability_subset"))\n    de.push_back("VK_KHR_portability_subset");\n',
           '  if (has_extension(des, "VK_KHR_portability_subset"))\n    de.push_back("VK_KHR_portability_subset");\n'
           "  const bool displayTiming = has_extension(des, PresentPacer::kExtension);\n"
           "  if (displayTiming) de.push_back(PresentPacer::kExtension);\n"),
          ("  load_device_functions(R.device, R.dynamicRenderingKHR);\n",
           "  load_device_functions(R.device, R.dynamicRenderingKHR);\n  presentPacer.device_ready(displayTiming);\n"),
          ("  ci.minImageCount = std::max(caps.minImageCount, 2u);\n",
           "  ci.minImageCount = std::max(caps.minImageCount, 2u);\n#ifdef __ANDROID__\n  ++ci.minImageCount;  // pictures wait for their time (present_pacer.h)\n#endif\n"),
          ("  checkpoint_pipeline_cache();\n  vk::checkpoint_shader_cache(R.frame);\n  latch_res_scale();\n",
           "  const uint64_t hitchCaches = rprof::now_ns();\n  checkpoint_pipeline_cache();\n  vk::checkpoint_shader_cache(R.frame);\n"
           "  const uint64_t hitchEvict = rprof::now_ns();\n  latch_res_scale();\n  hitch_log(hitchEvict - hitchCaches, rprof::now_ns() - hitchEvict);\n"),
          ("void save_renderer_caches() {\n", r"""void save_renderer_caches() {
"""),
          (old, '"Skylanders SWAP Force"'),''')
    once('''    patch(p, ("Buffer create_buffer(VkDeviceSize size, VkBufferUsageFlags usage,\\n",''',
         r'''    patch(p, ("void defer_buffer(Buffer b) { R.garbageBuffers.push_back(b); }\n", r"""void defer_buffer(Buffer b) { R.garbageBuffers.push_back(b); }
// WWHD_HITCH_LOG=1: every picture that came more than 6 ms off its time, and what the render thread did meanwhile
uint64_t hitchUploadNs = 0, hitchUploadBytes = 0;
static void hitch_log(uint64_t cachesNs, uint64_t evictNs) {
  static const bool on = getenv("WWHD_HITCH_LOG") != nullptr;
  if (!on) return;
  static uint64_t last = 0, pipes = 0, pipeNs = 0, up = 0, upB = 0, idle = 0, frames = 0, off = 0;
  static vk::ShaderStats sh;
  const uint64_t t = rprof::now_ns();
  const vk::ShaderStats s = vk::shader_stats();
  const double ms = last ? (t - last) / 1e6 : 0, want = gx2::picture_interval_ns() / 1e6;
  ++frames;
  if (last && std::fabs(ms - want) > 6) {
    ++off;
    LOG("[hitch] frame %llu: %.1f ms (idle %.1f, %llu pipelines %.1f, %llu shaders %.1f, textures %.1f ms %.1f MB, caches %.1f, evict %.1f)",
        (unsigned long long)R.frame, ms, (gx2::g_render_idle_ns - idle) / 1e6, (unsigned long long)(R.pipelineCreates - pipes),
        (R.pipelineCreateNs - pipeNs) / 1e6, (unsigned long long)(s.compiles - sh.compiles), (s.compileNs - sh.compileNs) / 1e6,
        (hitchUploadNs - up) / 1e6, (hitchUploadBytes - upB) / 1048576.0, cachesNs / 1e6, evictNs / 1e6);
  }
  if (frames % 600 == 0) { LOG("[hitch] %llu of the last 600 pictures were off", (unsigned long long)off); off = 0; }
  last = t; pipes = R.pipelineCreates; pipeNs = R.pipelineCreateNs; up = hitchUploadNs; upB = hitchUploadBytes; idle = gx2::g_render_idle_ns; sh = s;
}
"""),
          ("Buffer create_buffer(VkDeviceSize size, VkBufferUsageFlags usage,\n",''')
    # texture upload time
    once('''      ("        memcpy(staging.mapped,packed.data(),packed.size());\\n",''',
         r'''      ("    end_encoder();transition_image(s,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT);\n    for(uint32_t level=0;level<s->mips;++level) {\n",
       "    extern uint64_t hitchUploadNs, hitchUploadBytes;\n"
       "    struct Timer { uint64_t t = rprof::now_ns(); ~Timer() { hitchUploadNs += rprof::now_ns() - t; } } uploadTimer;\n"
       "    hitchUploadBytes += s->dataSize;\n"
       "    end_encoder();transition_image(s,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT);\n    for(uint32_t level=0;level<s->mips;++level) {\n"),
      ("        memcpy(staging.mapped,packed.data(),packed.size());\n",''')
    once('''patch(R + "gx2/gx2_core.cpp",\n''', r'''patch(R + "gx2/gx2.h", ("namespace gx2 {\n", "namespace gx2 {\nextern uint64_t g_render_idle_ns;  // time the render thread had nothing to do\nuint64_t picture_interval_ns();    // between two pictures of the game\n"))
patch(R + "gx2/gx2_core.cpp",
      ("                const uint64_t idle = rprof::enabled() ? rprof::now_ns() : 0;\n", "                const uint64_t idle = rprof::now_ns();\n"),
      ("                if (idle) rprof::add_idle(rprof::now_ns() - idle);\n",
       "                gx2::g_render_idle_ns += rprof::now_ns() - idle;\n                if (rprof::enabled()) rprof::add_idle(rprof::now_ns() - idle);\n"),
      ("static void render_thread_main() {\n", "uint64_t gx2::g_render_idle_ns = 0;\nstatic void render_thread_main() {\n"),
      ("static constexpr std::chrono::nanoseconds kVsyncPeriod(16683333);  // 59.94 Hz\n",
       "#ifdef __ANDROID__\n"
       "static constexpr std::chrono::nanoseconds kVsyncPeriod(16666667);  // phones: 60 / 120 Hz; 59.94 would drop a refresh every 17 s\n"
       "#else\nstatic constexpr std::chrono::nanoseconds kVsyncPeriod(16683333);  // 59.94 Hz\n#endif\n"
       "uint64_t gx2::picture_interval_ns() { return (uint64_t)kVsyncPeriod.count() * interp::effective_swap_interval(g_swap_interval); }\n"),
''')
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
