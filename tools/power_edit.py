"""Changes of 27 December 2026 that patch_runtime.py makes on top of its own, brought over from the Trap Team port:
less power (fewer whole-picture loads and stores, the real work reported to Android, 60 Hz at 30 and 60 fps, smart upscaling, a profile
for the compiler) and one frame thread for the sound (a guard: Trap Team starts its sound twice, SWAP Force only once).
Per file: (text after patch_runtime.py's own changes, new text)."""

EXTRA = {
  'runtime/src/gfx/vulkan/draw.cpp': [
    (r'''#include <unordered_map>
''',
     r'''#include <unordered_map>
#include <unordered_set>
'''),
    (r'''                         const std::array<Surface*, 8>& colors, const Surface* depth) {
''',
     r'''                         const std::array<Surface*, 8>& colors, const Surface* depth, uint32_t writable) {
'''),
    (r'''    if (colors[i] && colors[i]->fmt.kind == FormatInfo::FLOAT && ((colorControl >> (8 + i)) & 1)) {
''',
     r'''    if (colors[i] && (writable >> i & 1) && colors[i]->fmt.kind == FormatInfo::FLOAT && ((colorControl >> (8 + i)) & 1)) {
'''),
    (r'''                               : r[REGADDR::CB_TARGET_MASK] & ((1u << (4 * ncolor)) - 1);
''',
     r'''                               : r[REGADDR::CB_TARGET_MASK] & ((1u << (4 * ncolor)) - 1);
  for (uint32_t i = 0; i < 8; ++i)
    if (!(writable >> i & 1)) key.targetMask &= ~(15u << (4 * i));
'''),
    (r'''                   const std::array<Surface *, 8> &colors, Surface *depth) {
  if(preparation_stats_enabled())++R.cpuPreparation.pipelineLookups;
  const PipelineKey key = pipeline_key(r, vs, ps, fs, topology, colors, depth);
''',
     r'''                   const std::array<Surface *, 8> &colors, Surface *depth,
                   uint32_t writable = 0xFF) {  // targets this draw may write; the others only belong to the open pass
  if(preparation_stats_enabled())++R.cpuPreparation.pipelineLookups;
  const PipelineKey key = pipeline_key(r, vs, ps, fs, topology, colors, depth, writable);
'''),
    (r'''    b.colorWriteMask = (r[REGADDR::CB_TARGET_MASK] >> (4 * i)) & 15;
    b.blendEnable = colors[i] && colors[i]->fmt.kind == FormatInfo::FLOAT &&
''',
     r'''    b.colorWriteMask = (writable >> i & 1) ? (r[REGADDR::CB_TARGET_MASK] >> (4 * i)) & 15 : 0;
    b.blendEnable = colors[i] && (writable >> i & 1) && colors[i]->fmt.kind == FormatInfo::FLOAT &&
'''),
    (r'''  auto &p = pipeline(r, vs, ps, fs, topology, colors, depth);
  rprof::mark(rprof::kPipeline);
  if (!p.pipeline)
    return;  // the driver could not build it (logged once in pipeline())
  if(feedback_stats_enabled()) report_feedback_stats();
  if(vertex_window_stats_enabled()) report_vertex_window_stats();
  FeedbackStatsProbe feedbackProbe;
  auto* probe=feedback_stats_enabled()?&feedbackProbe:nullptr;
  auto vres = bind_stage(r, vs, p.sets[0], p.dynamicUniforms, sx, sy, colors, depth, probe);
  auto pres = bind_stage(r, ps, p.sets[1], p.dynamicUniforms, sx, sy, colors, depth, probe);
  // Texture uploads, feedback copies, and sampling transitions above may have
  // ended the previous pass. Reuse only its exact active attachment set.
  bool reusePass = R.rendering && R.passTracked && R.passColors == colors &&
                   std::equal(std::begin(slices), std::end(slices),
                              R.passSlices.begin()) &&
                   R.passDepth == depth && R.passDepthSlice == depthSlice &&
                   R.passWidth == width && R.passHeight == height;
''',
     r'''  // Does the draw change depth or stencil? (stencil: an operation other than "keep" and a write mask)
  const uint32_t dbControl = r[REGADDR::DB_DEPTH_CONTROL];
  const bool stencilOn = depth && depth->fmt.stencil && (dbControl & 1);
  const bool depthWrites = depth && (!tile_passes() || (dbControl & 4) ||
      (stencilOn && (dbControl & 0x000FF800u) && (r[REGADDR::DB_STENCILREFMASK] & 0x00FF0000u)) ||
      (stencilOn && (dbControl & 0x80) && (dbControl & 0xFF800000u) && (r[REGADDR::DB_STENCILREFMASK_BF] & 0x00FF0000u)));
  // The open pass can take the draw: it has the same targets, or more of them (then the draw leaves the others alone)
  const auto drawn = colors;  // what this draw writes
  auto openPassFits = [&](bool more) {
    if (!R.rendering || !R.passTracked || R.passDepth != depth || R.passDepthSlice != depthSlice ||
        R.passWidth != width || R.passHeight != height || (depthWrites && R.passDepthReadOnly)) return false;
    bool extra = false;
    for (int i = 0; i < 8; i++) {
      auto* c = R.passColors[i];
      if (c && c->layout != VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL) return false;
      if (drawn[i] ? c != drawn[i] || R.passSlices[i] != slices[i] : c != nullptr) {
        if (drawn[i] || !more) return false;
        extra = true;
      }
    }
    return !more || extra;
  };
  bool widened = tile_passes() && !aoPrivateReplay && R.enabledFeatures.independentBlend && drawn != std::array<Surface *, 8>{} && openPassFits(true);
  uint32_t writable = 0xFF;
  if (widened) {
    writable = 0;
    for (int i = 0; i < 8; i++) if (drawn[i]) writable |= 1u << i;
    colors = R.passColors;
  }
  Pipeline* chosen = &pipeline(r, vs, ps, fs, topology, colors, depth, writable);
  rprof::mark(rprof::kPipeline);
  if (!chosen->pipeline)
    return;  // the driver could not build it (logged once in pipeline())
  if(feedback_stats_enabled()) report_feedback_stats();
  if(vertex_window_stats_enabled()) report_vertex_window_stats();
  FeedbackStatsProbe feedbackProbe;
  auto* probe=feedback_stats_enabled()?&feedbackProbe:nullptr;
  auto vres = bind_stage(r, vs, chosen->sets[0], chosen->dynamicUniforms, sx, sy, drawn, depth, probe);
  auto pres = bind_stage(r, ps, chosen->sets[1], chosen->dynamicUniforms, sx, sy, drawn, depth, probe);
  if (widened && !openPassFits(true)) {
    // its textures ended the pass (one may be the other target): a pass with its own targets only
    colors = drawn;
    chosen = &pipeline(r, vs, ps, fs, topology, colors, depth);
    if (!chosen->pipeline) return;
    vres = bind_stage(r, vs, chosen->sets[0], chosen->dynamicUniforms, sx, sy, drawn, depth, probe);
    pres = bind_stage(r, ps, chosen->sets[1], chosen->dynamicUniforms, sx, sy, drawn, depth, probe);
    widened = false;
  }
  auto &p = *chosen;
  if (widened) std::copy(R.passSlices.begin(), R.passSlices.end(), std::begin(slices));
  // Texture uploads, feedback copies, and sampling transitions above may have
  // ended the previous pass. Reuse only its exact active attachment set.
  bool reusePass = R.rendering && R.passTracked && R.passColors == colors &&
                   std::equal(std::begin(slices), std::end(slices),
                              R.passSlices.begin()) &&
                   R.passDepth == depth && R.passDepthSlice == depthSlice &&
                   R.passWidth == width && R.passHeight == height && !(depthWrites && R.passDepthReadOnly);
'''),
    (r'''    end_encoder();
    std::array<VkRenderingAttachmentInfo, 8> attachments{};
    uint32_t ncolor = 0;
    for (int i = 0; i < 8; i++) {
      attachments[i] = {VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
      attachments[i].imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
      attachments[i].loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      attachments[i].storeOp = VK_ATTACHMENT_STORE_OP_STORE;
      if (colors[i]) {
        upload_surface(colors[i]);
''',
     r'''    const bool endedForDepth = depthWrites && R.rendering && R.passTracked && R.passDepthReadOnly && R.passDepth == depth && R.passColors == colors;
    end_encoder();
    std::array<VkRenderingAttachmentInfo, 8> attachments{};
    uint32_t ncolor = 0;
    // a clear that waits becomes the start of the pass, if the pass covers the whole image
    auto takes_clear = [&](Surface* s, VkRenderingAttachmentInfo& a) {
      if (!s->clearPending || s->extent.width != width || s->extent.height != height) return;
      s->clearPending = false;
      a.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
      a.clearValue = s->clearValue;
    };
    // Passes that began with a draw that leaves depth alone and later got one that writes it: they store it from the start
    static std::unordered_set<uint64_t> writesLater;
    const uint64_t passId = (uint64_t(depth ? depth->addr : 0) << 32 | (drawn[0] ? drawn[0]->addr : 0)) ^ ps->pipelineId * 0x9E3779B97F4A7C15ull;
    static uint64_t openPassId = 0;
    if (endedForDepth) writesLater.insert(openPassId);
    openPassId = passId;
    bool depthReadOnly = false;
    for (int i = 0; i < 8; i++) {
      attachments[i] = {VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
      attachments[i].imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
      attachments[i].loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      attachments[i].storeOp = VK_ATTACHMENT_STORE_OP_STORE;
      if (colors[i]) {
        upload_surface(colors[i]);
        takes_clear(colors[i], attachments[i]);
'''),
    (r'''      transition_image(depth, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL,
                       VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT |
                           VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT,
                       VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT |
                           VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT);
      da.imageView = layer_view(depth, depthSlice);
      da.imageLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
      da.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      da.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
''',
     r'''      da.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      takes_clear(depth, da);
      transition_image(depth, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL,
                       VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT |
                           VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT,
                       VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT |
                           VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT);
      da.imageView = layer_view(depth, depthSlice);
      da.imageLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
      if (da.loadOp != VK_ATTACHMENT_LOAD_OP_CLEAR) da.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
      da.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
      if (da.loadOp == VK_ATTACHMENT_LOAD_OP_LOAD && !depthWrites && R.properties.apiVersion >= VK_API_VERSION_1_3 &&
          !R.dynamicRenderingKHR && !writesLater.count(passId)) {
        da.storeOp = VK_ATTACHMENT_STORE_OP_NONE;
        depthReadOnly = true;
      }
'''),
    (r'''    vkCmdBeginRendering(cmd, &ri);
    ++R.renderPassCount;
    R.rendering = true;
    R.passTracked = true;
    R.passColors = colors;
    std::copy(std::begin(slices), std::end(slices), R.passSlices.begin());
    R.passDepth = depth;
''',
     r'''    if (pass_log()) LOG("[pass] begin %ux%u c %08X/%d %08X %08X z %08X/%d, DC %08X", width, height, colors[0] ? colors[0]->addr : 0, colors[0] ? int(colors[0]->fmt.pixel) : 0,
        colors[1] ? colors[1]->addr : 0, colors[2] ? colors[2]->addr : 0, depth ? depth->addr : 0, depth ? int(depth->fmt.pixel) : 0, r[REGADDR::DB_DEPTH_CONTROL]);
    vkCmdBeginRendering(cmd, &ri);
    ++R.renderPassCount;
    R.rendering = true;
    R.passTracked = true;
    R.passColors = colors;
    std::copy(std::begin(slices), std::end(slices), R.passSlices.begin());
    R.passDepth = depth;
    R.passDepthReadOnly = depthReadOnly;
'''),
    (r'''  for (auto *color : colors)
    if (color) mark_gpu_written(color);
  if (depth) mark_gpu_written(depth);
''',
     r'''  for (auto *color : drawn)
    if (color) mark_gpu_written(color);
  if (depthWrites) mark_gpu_written(depth);
  else if (depth) depth->gpuWritten = true;
'''),
  ],
  'runtime/src/gfx/vulkan/backend.h': [
    (r''' float ax=1,ay=1; // aspect-ratio factors of screen-shaped targets (surfaces.cpp)
''',
     r''' float ax=1,ay=1; // aspect-ratio factors of screen-shaped targets (surfaces.cpp)
 // A clear that has not been recorded yet (tile_passes): the next pass that draws into the image starts with it;
 // every other use carries it out first (transition_image).
 bool clearPending=false; VkClearValue clearValue{};
 // What a depth copy (GX2CopySurface) last put here: the same copy again changes nothing.
 struct CopyMark { VkImage source=VK_NULL_HANDLE; uint64_t sourceSeq=0,ownSeq=0; std::array<uint32_t,7> region{}; } copyMark;
'''),
    (r''' Surface* passDepth=nullptr;
''',
     r''' Surface* passDepth=nullptr; bool passDepthReadOnly=false;
'''),
    (r'''void end_encoder();
''',
     r'''void end_encoder();
bool pass_log();
// Fewer full-size loads and stores between memory and the tiles of a phone's GPU, same picture: clears become the start of
// the pass that follows, draws into fewer colour targets stay in the open pass, unchanged depth is not written back, a
// repeated depth copy is left out. WWHD_VK_TILE_PASSES=0: off.
bool tile_passes();
void carry_out_clear(Surface* s);
'''),
  ],
  'runtime/src/gfx/vulkan/settings.h': [
    (r'''void set_scale_filter(int filter);
''',
     r'''void set_scale_filter(int filter);
bool smart_upscale(); // edge-adaptive upscaling of a picture smaller than the screen (instead of the filter and FXAA)
void set_smart_upscale(bool on);
'''),
  ],
  'runtime/src/gfx/vulkan/settings.cpp': [
    (r'''void set_fxaa(bool v) { settings().fxaa.store(v,std::memory_order_relaxed); LOG("[gfx] FXAA %s",v?"on":"off"); }
''',
     r'''void set_fxaa(bool v) { settings().fxaa.store(v,std::memory_order_relaxed); LOG("[gfx] FXAA %s",v?"on":"off"); }
static std::atomic<bool> g_smart{[] { const char* e = std::getenv("WWHD_SMART_UPSCALE"); return !e || std::atoi(e) != 0; }()};
bool smart_upscale() { return g_smart.load(std::memory_order_relaxed); }
void set_smart_upscale(bool on) { g_smart.store(on,std::memory_order_relaxed); LOG("[gfx] smart upscaling %s",on?"on":"off"); }
'''),
  ],
  'runtime/src/gfx/vulkan/overlay_sdl.cpp': [
    (r'''    put("scaleFilter", {"WWHD_SCALE_FILTER"}, std::to_string(gfxvk::scale_filter()));
''',
     r'''    put("scaleFilter", {"WWHD_SCALE_FILTER"}, std::to_string(gfxvk::scale_filter()));
    put("smartUpscale", {"WWHD_SMART_UPSCALE"}, gfxvk::smart_upscale() ? "1" : "0");
'''),
    (r'''    if (saved("resScale", {"WWHD_RES_SCALE"})) gfxvk::set_res_scale((float)num("resScale"));
''',
     r'''    if (saved("resScale", {"WWHD_RES_SCALE"})) gfxvk::set_res_scale((float)num("resScale"));
    else if (const char* e = getenv("WWHD_RES_SCALE")) gfxvk::set_res_scale((float)atof(e));  // env.txt on the phone comes after the first look
'''),
    (r'''    if (saved("scaleFilter", {"WWHD_SCALE_FILTER"})) gfxvk::set_scale_filter((int)num("scaleFilter"));
''',
     r'''    if (saved("scaleFilter", {"WWHD_SCALE_FILTER"})) gfxvk::set_scale_filter((int)num("scaleFilter"));
    if (saved("smartUpscale", {"WWHD_SMART_UPSCALE"})) gfxvk::set_smart_upscale(num("smartUpscale") != 0);
'''),
    (r'''
int scale_filter() { return gfxvk::scale_filter(); }
''',
     r'''
bool smart_upscale() { return gfxvk::smart_upscale(); }
void set_smart_upscale(bool on) { gfxvk::set_smart_upscale(on); graphics_changed(); }
int scale_filter() { return gfxvk::scale_filter(); }
'''),
  ],
  'runtime/src/overlay/hostui.h': [
    (r'''void graphics_changed();           // an option changed: the AppKit host saves its options and refreshes the title
''',
     r'''void graphics_changed();           // an option changed: the AppKit host saves its options and refreshes the title
bool smart_upscale();              // edge-adaptive upscaling (gfx/vulkan/present.cpp)
void set_smart_upscale(bool on);
'''),
  ],
  'runtime/src/platform/perf_hint.cpp': [
    (r'''#include <android/thermal.h>
''',
     r'''#include <android/thermal.h>
#include <pthread.h>
'''),
    (r'''bool g_changed = false;
''',
     r'''bool g_changed = false;
struct WorkClock { clockid_t id; int64_t last; };
std::vector<WorkClock> g_clocks;  // CPU time of each of these threads
'''),
    (r'''    return on;
''',
     r'''    return on;
}

// WWHD_PERF_HINT=1: report the frame interval, as before 27 December 2026. Always on budget, so the system never learned
// how little work a frame is and kept the clocks up (2.5 GHz at 40 % load on a Snapdragon 8 Elite Gen 5): heat for nothing.
bool report_interval() {
    static const bool on = [] { const char* e = getenv("WWHD_PERF_HINT"); return e && atoi(e) == 1; }();
    return on;
}
int64_t clock_ns(clockid_t id) {
    timespec t{};
    return clock_gettime(id, &t) ? 0 : int64_t(t.tv_sec) * 1'000'000'000 + t.tv_nsec;
}
// What the frame cost: the busiest thread's CPU time, with room for the part that waits (GPU, other threads). A late frame
// counts in full and makes the room larger for a while, so the clocks go up at once and come down slowly.
int64_t frame_work(int64_t interval, int64_t target) {
    static double room = 1.5;
    int64_t most = 0;
    for (WorkClock& w : g_clocks) {
        const int64_t now = clock_ns(w.id);
        if (w.last && now > w.last) most = std::max(most, now - w.last);
        w.last = now;
    }
    // Late: the last frames together, not one long one that the next makes up for (5 % of all frames at a steady 30 fps)
    static double mean = 0;
    mean = mean ? mean * 0.75 + interval * 0.25 : double(interval);
    const bool late = mean > target * 1.12;
    room = late ? std::min(room * 1.2, 3.0) : std::max(room * 0.998, 1.4);
    const int64_t work = std::max<int64_t>(int64_t(most * room), 1'000'000);
    static int frames = 0; static int64_t sum = 0; static int lates = 0;
    sum += work; lates += late;
    if (++frames == 900) {
        LOG("[perf] work reported %.1f ms of %.1f ms per frame, room %.2f, %d late frames of 900", sum / 9e8, target / 1e6, room, lates);
        frames = 0; sum = 0; lates = 0;
    }
    return late ? std::max(interval, work) : work;
'''),
    (r'''    g_tids.push_back((int32_t)gettid());
''',
     r'''    g_tids.push_back((int32_t)gettid());
    clockid_t id;
    if (!pthread_getcpuclockid(pthread_self(), &id)) g_clocks.push_back({id, 0});
'''),
    (r'''    // the frame interval: on budget it equals the target; longer frames ask for higher clocks
    if (g_session && interval > 0 && interval < 1'000'000'000)
        APerformanceHint_reportActualWorkDuration(g_session, interval);
''',
     r'''    if (g_session && interval > 0 && interval < 1'000'000'000)
        APerformanceHint_reportActualWorkDuration(g_session, report_interval() ? interval : frame_work(interval, target));
'''),
  ],
  'runtime/src/platform/display_rate.cpp': [
    (r'''// The AppKit host reports it in gfx/display.mm.
''',
     r'''// The AppKit host reports it in gfx/display.mm.
// 30 and 60 fps ask for 60 Hz: it saves power.
'''),
    (r'''#include <cmath>
''',
     r'''#include <cmath>
#include <cstdlib>
'''),
    (r'''    if (!maxHz) maxHz = (int)std::lround(call_float("maxRefreshRate"));
    const int want = interp::mode() == 1 && interp::fps() > 60 && maxHz > 60 ? std::min(interp::fps(), maxHz) : 0;
    if (want != requested) {
        requested = want;
        request((float)want);
        if (want) LOG("[display] %d fps frame interpolation: asking for a %d Hz display mode (the display offers up to %d Hz)", interp::fps(), want, maxHz);
''',
     r'''    // 30 and 60 fps need no more than 60 Hz; left alone, a 120 Hz screen shows each picture four times and costs power for it
    // (WWHD_DISPLAY_60=0: leave the choice to the system)
    static const bool slower = [] { const char* e = getenv("WWHD_DISPLAY_60"); return !e || atoi(e) != 0; }();
    if (!maxHz) maxHz = (int)std::lround(call_float("maxRefreshRate"));
    const int want = interp::mode() == 1 && interp::fps() > 60 && maxHz > 60 ? std::min(interp::fps(), maxHz) : maxHz > 60 && slower ? 60 : 0;
    if (want != requested) {
        requested = want;
        request((float)want);
        if (want) LOG("[display] asking for a %d Hz display mode (the display offers up to %d Hz)", want, maxHz);
'''),
  ],
  'runtime/src/gfx/vulkan/backend.cpp': [
    (r'''void end_encoder() {
  if (R.rendering) {
''',
     r'''bool pass_log() {  // WWHD_PASS_LOG=n: every pass of frame n and what ended it
  static const uint64_t at = [] { const char* e = std::getenv("WWHD_PASS_LOG"); return e ? strtoull(e, nullptr, 10) : 0ull; }();
  return at && R.frame == at;
}
bool tile_passes() {
  // 2: in every other frame, to compare neighbouring pictures (tools/tile_test.ps1)
  static const int mode = [] { const char* e = std::getenv("WWHD_VK_TILE_PASSES"); return e ? atoi(e) : 1; }();
  return mode == 2 ? (R.frame & 1) != 0 : mode != 0;
}
void carry_out_clear(Surface* s) {
  if (!s->clearPending) return;
  s->clearPending = false;
  transition_image(s, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_TRANSFER_WRITE_BIT);
  VkImageSubresourceRange range{s->aspect, 0, 1, 0, 1};
  if (s->fmt.depth) vkCmdClearDepthStencilImage(command_buffer(), s->image, s->layout, &s->clearValue.depthStencil, 1, &range);
  else vkCmdClearColorImage(command_buffer(), s->image, s->layout, &s->clearValue.color, 1, &range);
}
void end_encoder() {
  if (R.rendering) {
    if (pass_log()) LOG("[pass]   end after draw %llu", (unsigned long long)R.drawCount);
'''),
    (r'''                      VkPipelineStageFlags stage, VkAccessFlags access) {
''',
     r'''                      VkPipelineStageFlags stage, VkAccessFlags access) {
  if (s->clearPending) carry_out_clear(s);
'''),
    (r'''             access == VK_ACCESS_SHADER_READ_BIT) return;
''',
     r'''             access == VK_ACCESS_SHADER_READ_BIT) return;
  if (pass_log()) LOG("[pass]   image %08X %ux%u fmt %d layout %d -> %d%s", s->addr, s->extent.width, s->extent.height, int(s->fmt.pixel), int(s->layout), int(layout), R.rendering ? " (breaks)" : "");
'''),
    (r'''static void quit_game() {
''',
     r'''#ifdef WWHD_GAME_PROFILE  // tools/profile_build.ps1: the counters are written here, _Exit skips the usual place
extern "C" int __llvm_profile_write_file(void);
#endif
static void quit_game() {
#ifdef WWHD_GAME_PROFILE
  __llvm_profile_write_file();
#endif
'''),
    (r'''      uint64_t frames = gx2::flips_presented();
''',
     r'''      uint64_t frames = gx2::flips_presented();
#ifdef WWHD_GAME_PROFILE
      static int polls = 0;
      if (++polls % 40 == 0) __llvm_profile_write_file();  // every 20 s: a run that is stopped still counts
#endif
'''),
  ],
  'runtime/src/gfx/vulkan/present.cpp': [
    (r'''}
vec3 toLinear(vec3 c) {
''',
     r'''}
// Edge-adaptive upscaling after AMD FidelityFX Super Resolution 1 (EASU; Copyright (c) 2021 Advanced Micro Devices, Inc., MIT
// licence): 12 texels around the point, weighted with a kernel that is turned along the edge and stretched there. One pass, for a
// picture drawn smaller than the screen.
void easuSet(inout vec2 dir,inout float len,float w,float a,float b,float c,float d,float e) {
 float dc=d-c,cb=c-b,dx=d-b,lx=clamp(abs(dx)/max(max(abs(dc),abs(cb)),1e-5),0.0,1.0);
 float ec=e-c,ca=c-a,dy=e-a,ly=clamp(abs(dy)/max(max(abs(ec),abs(ca)),1e-5),0.0,1.0);
 dir+=vec2(dx,dy)*w;len+=(lx*lx+ly*ly)*w;
}
void easuTap(inout vec3 sum,inout float weight,vec2 off,vec2 dir,vec2 len,float lob,float clp,vec3 c) {
 vec2 v=vec2(dot(off,dir),dot(off,vec2(-dir.y,dir.x)))*len;
 float d2=min(dot(v,v),clp),wb=0.4*d2-1.0,wa=lob*d2-1.0;
 wb*=wb;wa*=wa;wb=1.5625*wb-0.5625;float w=wb*wa;sum+=c*w;weight+=w;
}
vec3 easu(vec2 at) {
 ivec2 size=textureSize(image,0),top=size-1;vec2 p=at*vec2(size)-0.5,fp=floor(p);p-=fp;ivec2 o=ivec2(fp);
#define T(x,y) texelFetch(image,clamp(o+ivec2(x,y),ivec2(0),top),0).rgb
 vec3 b=T(0,-1),c=T(1,-1),e=T(-1,0),f=T(0,0),g=T(1,0),h=T(2,0),i=T(-1,1),j=T(0,1),k=T(1,1),l=T(2,1),n=T(0,2),q=T(1,2);
#undef T
 const vec3 y=vec3(0.5,1.0,0.5);
 float lb=dot(b,y),lc=dot(c,y),le=dot(e,y),lf=dot(f,y),lg=dot(g,y),lh=dot(h,y),li=dot(i,y),lj=dot(j,y),lk=dot(k,y),ll=dot(l,y),ln=dot(n,y),lo=dot(q,y);
 vec2 dir=vec2(0);float len=0.0;
 easuSet(dir,len,(1.0-p.x)*(1.0-p.y),lb,le,lf,lg,lj);
 easuSet(dir,len,p.x*(1.0-p.y),lc,lf,lg,lh,lk);
 easuSet(dir,len,(1.0-p.x)*p.y,lf,li,lj,lk,ln);
 easuSet(dir,len,p.x*p.y,lg,lj,lk,ll,lo);
 float d2=dot(dir,dir);dir=d2<1.0/32768.0?vec2(1,0):dir/sqrt(d2);
 len*=0.5;len*=len;
 float stretch=1.0/max(abs(dir.x),abs(dir.y)),lob=0.5-0.29*len;
 vec2 len2=vec2(1.0+(stretch-1.0)*len,1.0-0.5*len);
 vec3 sum=vec3(0);float w=0.0;
#define TAP(x,y,c) easuTap(sum,w,vec2(x,y)-p,dir,len2,lob,1.0/lob,c)
 TAP(0,-1,b);TAP(1,-1,c);TAP(-1,0,e);TAP(0,0,f);TAP(1,0,g);TAP(2,0,h);TAP(-1,1,i);TAP(0,1,j);TAP(1,1,k);TAP(2,1,l);TAP(0,2,n);TAP(1,2,q);
#undef TAP
 vec3 r=sum/w,soft=mix(mix(f,g,p.x),mix(j,k,p.x),p.y);
 r+=0.35*(r-soft);  // a little sharpening in the same pass; the limits below keep it from ringing
 return clamp(r,min(min(f,g),min(j,k)),max(max(f,g),max(j,k)));
}
vec3 toLinear(vec3 c) {
'''),
    (r''' if(params.aa!=0)c=fxaa(at);
''',
     r''' if(params.sharp<0.0)c=easu(at);
 else if(params.aa!=0)c=fxaa(at);
'''),
    (r'''PresentParams present_params(bool aa,int filter,float scale,bool sourceLinear,bool targetLinear) {
''',
     r'''PresentParams present_params(bool aa,int filter,float scale,bool sourceLinear,bool targetLinear) {
 if(smart_upscale()&&filter!=2&&scale>1.02f)return {0,sourceLinear==targetLinear?0:targetLinear?1:2,-1.0f,1};
'''),
  ],
  'runtime/src/gfx/vulkan/surfaces.cpp': [
    (r'''        s->layout=VK_IMAGE_LAYOUT_UNDEFINED;s->use={};
''',
     r'''        s->layout=VK_IMAGE_LAYOUT_UNDEFINED;s->use={};s->clearPending=false;s->copyMark={};
'''),
    (r'''    s->image=VK_NULL_HANDLE;s->memory=VK_NULL_HANDLE;s->view=VK_NULL_HANDLE;s->layout=VK_IMAGE_LAYOUT_UNDEFINED;s->use={};
''',
     r'''    s->image=VK_NULL_HANDLE;s->memory=VK_NULL_HANDLE;s->view=VK_NULL_HANDLE;s->layout=VK_IMAGE_LAYOUT_UNDEFINED;s->use={};s->clearPending=false;s->copyMark={};
'''),
    (r'''void clear_color(const uint32_t*,uint32_t cb,const float rgba[4]) {
    uint32_t first,num;auto* s=surface_from_color_buffer(cb,&first,&num);if(!s)return;
''',
     r'''// the whole image in one go: one 2D layer, one level
static bool can_defer_clear(const Surface* s,uint32_t first,uint32_t num) {
    return tile_passes()&&s->imageType==VK_IMAGE_TYPE_2D&&s->mips==1&&s->arrayLayers==1&&first==0&&num>=1;
}
void clear_color(const uint32_t*,uint32_t cb,const float rgba[4]) {
    uint32_t first,num;auto* s=surface_from_color_buffer(cb,&first,&num);if(!s)return;
    if(pass_log())LOG("[pass] clear color %08X %ux%u",s->addr,s->extent.width,s->extent.height);
'''),
    (r'''    end_encoder();
    if(s->imageType==VK_IMAGE_TYPE_3D&&(first||num<s->extent.depth)) {
''',
     r'''    end_encoder();
    if(can_defer_clear(s,first,num)) { s->clearValue.color=value;s->clearPending=true;mark_gpu_written(s);return; }
    if(s->imageType==VK_IMAGE_TYPE_3D&&(first||num<s->extent.depth)) {
'''),
    (r'''    VkImageAspectFlags aspects=0;if(flags&1)aspects|=VK_IMAGE_ASPECT_DEPTH_BIT;if((flags&2)&&s->fmt.stencil)aspects|=VK_IMAGE_ASPECT_STENCIL_BIT;
    if(!aspects)return;
''',
     r'''    if(pass_log())LOG("[pass] clear depth %08X %ux%u",s->addr,s->extent.width,s->extent.height);
    VkImageAspectFlags aspects=0;if(flags&1)aspects|=VK_IMAGE_ASPECT_DEPTH_BIT;if((flags&2)&&s->fmt.stencil)aspects|=VK_IMAGE_ASPECT_STENCIL_BIT;
    if(!aspects)return;
    if(aspects==s->aspect&&can_defer_clear(s,first,num)) {
        end_encoder();s->clearValue.depthStencil={depth,stencil};s->clearPending=true;mark_gpu_written(s);return;
    }
'''),
    (r'''        }
        end_encoder();
''',
     r'''        }
        const std::array<uint32_t,7> region{gpuLevel,srcSlice,dstSlice,sw,sh,tw,th};
        const bool marked=tile_passes()&&!self&&gpuSrc->fmt.depth&&dst->arrayLayers==1;
        if(marked&&dst->copyMark.source==gpuSrc->image&&dst->copyMark.sourceSeq==gpuSrc->writeSeq&&
           dst->copyMark.ownSeq==dst->writeSeq&&dst->copyMark.region==region)return;
        end_encoder();
'''),
    (r'''        mark_gpu_written(dst);
        write_back_linear_copy(dst,dstSlice,d,dbase,dstMip,dstSlice,cw,ch);
''',
     r'''        mark_gpu_written(dst);
        if(marked)dst->copyMark={gpuSrc->image,gpuSrc->writeSeq,dst->writeSeq,region};
        write_back_linear_copy(dst,dstSlice,d,dbase,dstMip,dstSlice,cw,ch);
'''),
  ],
  'runtime/src/hle/ax.cpp': [
    (r'''std::atomic<bool> g_running{false};
''',
     r'''std::atomic<bool> g_running{false};
// Which frame thread is the present one. The game starts the sound twice (AXInit, AXQuit, AXInit); with g_running alone the
// first thread slept through the stop now and then and went on beside the second: twice the sound, of which the
// output threw away 200 ms again and again.
std::atomic<uint32_t> g_run{0};
'''),
    (r'''void frame_thread() {
    Cpu* c = threads::make_service_cpu("AX frame", 0x20000);
    audio::thread_priority();
    host::set_thread_name("AX frame");
    threads::set_service_core(0);  // the game's audio threads live on core 0
    auto next = std::chrono::steady_clock::now();
    while (g_running) {
''',
     r'''void frame_thread(uint32_t run) {
    Cpu* c = threads::make_service_cpu("AX frame", 0x20000);
    audio::thread_priority();
    host::set_thread_name("AX frame");
    threads::set_service_core(0);  // the game's audio threads live on core 0
    auto next = std::chrono::steady_clock::now();
    while (g_running && run == g_run) {
'''),
    (r'''        bool took = needs_core && threads::ensure_core();
''',
     r'''        if (needs_core) threads::ensure_core();
'''),
    (r'''        if (took) threads::release_core();
''',
     r'''        threads::release_core();  // always: a callback that had to wait comes back with a core and would keep it
'''),
    (r'''    std::thread(frame_thread).detach();
''',
     r'''    std::thread(frame_thread, ++g_run).detach();
'''),
  ],
}
