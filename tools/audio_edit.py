#!/usr/bin/env python3
"""Adds the audio changes (hle/ax.cpp, audio_out.cpp, threads.cpp) to patch_runtime.py. usage: audio_edit.py [patch_runtime.py]

Safe to run again. All anchors are checked before the file is written."""
import os
import sys

P = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "patch_runtime.py")
s = open(P, encoding="utf-8", newline="").read()
if "audio_edit.py" in s:
    sys.exit("already there")
s = s.replace("\r\n", "\n")


def sub(old, new):
    global s
    assert s.count(old) == 1, "%d matches for %r" % (s.count(old), old[:90])
    s = s.replace(old, new)


def tup(old, new):
    """one (old, new) pair for a patch() call; old is text of the pristine file"""
    assert "'''" not in old + new
    return "      (r'''" + old + "''',\n       r'''" + new + "'''),\n"


# ---------------------------------------------------------------- audio_out.cpp: the queue to the device
OUT = (
    ('''constexpr int kTarget = kRate * 40 / 1000;
''', '''// SWAP Force: the level to keep. At least 40 ms, more where the device fetches large pieces (Android:
// 21 ms at once), and 10 ms more after every short gap, up to 60 ms on top.
std::atomic<int> g_target{kRate * 40 / 1000};
int g_base_target = kRate * 40 / 1000;
std::atomic<uint32_t> g_gaps{0};
// consumer side: a gap neither starts nor ends with a jump
constexpr int kFade = kRate / 200;  // 5 ms
float g_tail[2] = {};               // the last sound, falling to silence
int g_fade = 0;                     // frames of the fade in that are left
bool g_waiting = true;              // silent until the queue is filled again
std::chrono::steady_clock::time_point g_last_gap;
'''),
    ('''#include <atomic>
#include <cstdio>
''', '''#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
'''),
    ('''    if (g_flush.exchange(false)) r = w;
    uint32_t avail = w - r, n = std::min<uint32_t>(avail, frames);
    for (uint32_t i = 0; i < n; i++) {
        uint32_t idx = (r + i) & (kCapacity - 1);
        out[i * 2] = g_ring[idx * 2];
        out[i * 2 + 1] = g_ring[idx * 2 + 1];
    }
    if (n < frames) {  // underrun: silence
        memset(out + n * 2, 0, (frames - n) * 4);
        g_underrun += frames - n;
    }
''', '''    const int target = g_target.load(std::memory_order_relaxed);
    if (g_flush.exchange(false)) { r = w; g_waiting = true; }
    if ((int)(w - r) > target + kRate / 5) {  // the device was stopped (app in the background): no old sound
        r = w - (uint32_t)target;
        g_fade = kFade;
    }
    uint32_t avail = w - r, n = std::min<uint32_t>(avail, frames);
    if (g_waiting) {
        if ((int)avail >= target * 3 / 4) {
            g_waiting = false;
            g_fade = kFade;
            // a longer queue helps against short gaps only, not when the game stood still (save states)
            if (std::chrono::steady_clock::now() - g_last_gap < std::chrono::milliseconds(150))
                g_target = std::min(target + kRate / 100, g_base_target + kRate * 60 / 1000);
        }
        else n = 0;
    }
    for (uint32_t i = 0; i < frames; i++) {
        const uint32_t idx = (r + i) & (kCapacity - 1);
        const float in = i >= n ? 0.0f : g_fade > 0 ? 1.0f - (float)g_fade / kFade : 1.0f;
        if (i < n && g_fade > 0) g_fade--;
        for (int ch = 0; ch < 2; ch++) {
            if (i < n && in == 1.0f) {
                g_tail[ch] = out[i * 2 + ch] = g_ring[idx * 2 + ch];
            } else {
                g_tail[ch] *= 0.985f;
                const float v = g_tail[ch] + (i < n ? g_ring[idx * 2 + ch] * in : 0.0f);
                out[i * 2 + ch] = (int16_t)std::clamp(v, -32768.0f, 32767.0f);
            }
        }
    }
    if (n < frames) {
        g_underrun += frames - n;
        const auto now = std::chrono::steady_clock::now();
        if (!g_waiting) {  // a new gap
            g_waiting = true;
            g_gaps++;
            g_last_gap = now;
        }
    } else if (target > g_base_target && std::chrono::steady_clock::now() - g_last_gap > std::chrono::seconds(60)) {
        g_target = target - kRate / 100;
        g_last_gap = std::chrono::steady_clock::now();
    }
'''),
    ('''    if(const char* v=getenv("WWHD_AUDIO_VOLUME"))SDL_SetAudioStreamGain(g_unit,(float)atof(v));
''', '''    if(const char* v=getenv("WWHD_AUDIO_VOLUME"))SDL_SetAudioStreamGain(g_unit,(float)atof(v));
    SDL_AudioSpec dev{};int piece=0;
    if(SDL_GetAudioDeviceFormat(SDL_GetAudioStreamDevice(g_unit),&dev,&piece)&&dev.freq>0) {
      piece=(int)((int64_t)piece*kRate/dev.freq);
      g_base_target=std::clamp(piece+kRate*36/1000,kRate*40/1000,kRate*90/1000);g_target=g_base_target;
      LOG("[audio] device: %d Hz, %d channels, pieces of %.1f ms; queue %.1f ms",dev.freq,dev.channels,piece*1000.0/kRate,g_base_target*1000.0/kRate);
    }
'''),
    ('''    if (!g_unit) return kTarget;
''', '''    if (!g_unit) return g_target;
'''),
    ('''int target_frames() { return kTarget; }
''', '''int target_frames() { return g_target; }

uint32_t gaps() { return g_gaps; }

// for the threads that make the sound: Android's audio priority (apps may set it), above the game's threads
void thread_priority() {
    if (getenv("WWHD_NO_QOS")) return;
#if defined(_WIN32)
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);
#elif defined(__linux__)
    if (setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), -16)) LOG("[audio] thread priority not raised");
#endif
}
'''),
    ('''#include "runtime.h"
''', '''#include "platform/host.h"
#include "runtime.h"
'''),
)

# ---------------------------------------------------------------- ax.cpp
AX = (
    # gains and cut off voices
    ('''void process_voices() {
    log_stats();
''', '''// SWAP Force: no jumps. The game sets new volumes without a delta: they are reached over one frame.
// A voice that is stopped in the middle of its sound leaves its last value, which falls to zero (AX
// calls it depop). None of this is in save states: a loaded one starts with fresh voices.
struct Smooth {
    bool heard = false;  // the gains below belong to the running sound
    float last = 0;      // last sample, before the device mix
    float ve = 0;
    float gain[kTvChannels + kDrcChannels][kBuses] = {};
};
Smooth g_smooth[kMaxVoices];
float g_depop[kTvChannels + kDrcChannels][kBuses] = {};

void cut_voice(const Voice& v) {  // g_ax_mutex held
    Smooth& m = g_smooth[&v - g_voices];
    if (m.heard && m.last != 0)
        for (int c = 0; c < kTvChannels + kDrcChannels; c++)
            for (int b = 0; b < kBuses; b++) g_depop[c][b] += m.last * m.gain[c][b];
    m = Smooth{};
}

void mix_smooth(const float* in, float* out, ChMix& m, float& gain, bool heard) {
    const float to = m.vol / 32768.0f;
    if (m.delta) {
        mix_into(in, out, m);
        gain = m.vol / 32768.0f;
        return;
    }
    const float from = heard ? gain : to, d = (to - from) / kSamples;
    gain = to;
    if (d == 0) {
        if (to != 0)
            for (int i = 0; i < kSamples; i++) out[i] += in[i] * to;
    } else {
        for (int i = 0; i < kSamples; i++) out[i] += in[i] * (from + d * (i + 1));
    }
}

void mix_depop() {
    for (int c = 0; c < kTvChannels + kDrcChannels; c++)
        for (int b = 0; b < kBuses; b++) {
            float v = g_depop[c][b];
            if (v == 0) continue;
            float* out = c < kTvChannels ? g_tv_bus[b][c] : g_drc_bus[b][c - kTvChannels];
            for (int i = 0; i < kSamples; i++) {
                v *= 0.97f;
                out[i] += v;
            }
            g_depop[c][b] = std::fabs(v) < 64.0f ? 0.0f : v;
        }
}

void process_voices() {
    log_stats();
'''),
    ('''        decode(v, buf);
        apply_envelope(v, buf);
''', '''        decode(v, buf);
        Smooth& m = g_smooth[&v - g_voices];
        if (m.heard && !v.ve_delta && m.ve != v.ve_vol / 32768.0f) {
            const float to = v.ve_vol / 32768.0f, d = (to - m.ve) / kSamples;
            for (int i = 0; i < kSamples; i++) buf[i] *= m.ve + d * (i + 1);
        } else {
            apply_envelope(v, buf);
        }
        m.ve = v.ve_vol / 32768.0f;
'''),
    ('''                if (v.tv[c][b].vol || v.tv[c][b].delta) mix_into(buf, g_tv_bus[b][c], v.tv[c][b]);
''', '''                mix_smooth(buf, g_tv_bus[b][c], v.tv[c][b], m.gain[c][b], m.heard);
'''),
    ('''                if (drc[c][b].vol || drc[c][b].delta) mix_into(buf, g_drc_bus[b][c], drc[c][b]);
        if (!v.state) st32(v.vpb + kVpbState, 0);
''', '''                mix_smooth(buf, g_drc_bus[b][c], drc[c][b], m.gain[kTvChannels + c][b], m.heard);
        m.heard = true;
        m.last = buf[kSamples - 1];
        if (!v.state) { st32(v.vpb + kVpbState, 0); cut_voice(v); }
'''),
    ('''// ------------------------------------------------------------------ aux, final mix, output (guest buffers)
''', '''// ------------------------------------------------------------------ aux, final mix, output (guest buffers)
// SWAP Force: 32 -> 48 kHz after the final mix, where all of the game's sound passes. AX uses a FIR
// filter; straight lines between the samples lose 4 dB at 12 kHz and add mirror tones above 16 kHz.
struct Upsampler {
    static constexpr int kTaps = 24;
    float hist[kTaps] = {};
    static const float (*table())[kTaps] {
        static float h[3][kTaps];
        static const bool once = [] {
            for (int p = 0; p < 3; p++) {
                double sum = 0;
                for (int k = 0; k < kTaps; k++) {
                    const double t = k - (kTaps / 2 - 1) - p / 3.0, x = 3.14159265358979 * t, c = 0.94;
                    const double w = std::cos(x / (kTaps + 1)), sinc = t == 0 ? c : std::sin(c * x) / x;
                    sum += h[p][k] = (float)(sinc * w * w);
                }
                for (float& v : h[p]) v = (float)(v / sum);
            }
            return true;
        }();
        (void)once;
        return h;
    }
    void run(const int32_t* in, int32_t* out) {
        const auto* h = table();
        float x[kTaps + kSamples];
        memcpy(x, hist, sizeof hist);
        for (int i = 0; i < kSamples; i++) x[kTaps + i] = (float)in[i];
        for (int n = 0; n < kSamples48; n++) {
            const float *f = h[n * 2 % 3], *s = x + n * 2 / 3;
            float v = 0;
            for (int k = 0; k < kTaps; k++) v += f[k] * s[k];
            out[n] = (int32_t)std::lrintf(v);
        }
        memcpy(hist, x + kSamples, sizeof hist);
    }
};
Upsampler g_post_up[2][2];  // [device][L/R]

'''),
    ('''void final_mix_lr(uint32_t data, int n, float* hist, int32_t lr[2][kSamples48]) {
''', '''void final_mix_lr(uint32_t data, int n, Upsampler* up, int32_t lr[2][kSamples48]) {
'''),
    ('''            upsample(in, lr[ch], hist[ch], 0);
''', '''            up[ch].run(in, lr[ch]);
'''),
    ('''    final_mix_lr(G.tv48, n_tv, g_post_hist[0], tv_lr);
    final_mix_lr(G.drc48, n_drc, g_post_hist[1], drc_lr);
''', '''    final_mix_lr(G.tv48, n_tv, g_post_up[0], tv_lr);
    if (g_output.play_drc) final_mix_lr(G.drc48, n_drc, g_post_up[1], drc_lr);
'''),
    ('''    memset(g_post_hist, 0, sizeof g_post_hist);
''', '''    for (auto& d : g_post_up) d[0] = d[1] = Upsampler{};
    for (auto& m : g_smooth) m = Smooth{};
    memset(g_depop, 0, sizeof g_depop);
'''),
    ('''float g_post_hist[2][2] = {};  // upsampling after the final mix: [device][L/R]
''', ''''''),
    # the frame thread
    ('''void frame_thread() {
    Cpu* c = threads::make_service_cpu("AX frame", 0x20000);
''', '''// debug: WWHD_AX_STATS=1 logs the timing of the frames, only seconds with a problem at WWHD_AX_STATS=2
void frame_stats(std::chrono::steady_clock::time_point now, double work_ms) {
    static const int on = getenv("WWHD_AX_STATS") ? atoi(getenv("WWHD_AX_STATS")) : 0;
    if (!on) return;
    static auto last = now, second = now;
    static double gap = 0, work = 0;
    static int frames = 0, low = 1 << 30;
    static uint32_t gaps = 0;
    gap = std::max(gap, std::chrono::duration<double, std::milli>(now - last).count());
    work = std::max(work, work_ms);
    low = std::min(low, audio::buffered_frames());
    last = now;
    frames++;
    if (now - second < std::chrono::seconds(1)) return;
    const uint32_t g = audio::gaps();
    if (on != 2 || g != gaps || gap > 15)
        LOG("[ax] %d frames, longest pause %.1f ms, longest frame %.1f ms, queue at least %.1f of %.1f ms, gaps %u", frames, gap, work,
            low / 48.0, audio::target_frames() / 48.0, g - gaps);
    gaps = g;
    second = now;
    gap = work = 0;
    frames = 0;
    low = 1 << 30;
}

}  // namespace
void swap_mixer_tick();  // threads.cpp
namespace {
void frame_thread() {
    Cpu* c = threads::make_service_cpu("AX frame", 0x20000);
    audio::thread_priority();
'''),
    ('''        double stretch = 1.0 + std::clamp(level * 0.05, -0.05, 0.05);
        next += std::chrono::microseconds((int64_t)(3000 * stretch));
        threads::service_begin();  // a save state waits until the frame is done (voices, callbacks)
''', '''        double stretch = 1.0 + std::clamp(level * 0.05, -0.05, 0.05);
        if (level < -0.4) stretch = 2.0 / 3;  // after a stall: refill in 0.1 s, not over seconds of crackling
        next += std::chrono::microseconds((int64_t)(3000 * stretch));
        threads::service_begin();  // a save state waits until the frame is done (voices, callbacks)
        const auto begun = std::chrono::steady_clock::now();
'''),
    ('''            process_voices();
        }
        bool took = threads::ensure_core();  // callbacks run guest code
''', '''            process_voices();
            mix_depop();
        }
        swap_mixer_tick();
        // On the console this frame is an interrupt. Here a guest thread only gives its core away at a
        // function entry, which took up to 13 ms. FMOD's final mix callbacks only copy from its ring
        // buffer, so they do not wait for a core; other callbacks (this game has none) would.
        bool needs_core = false;
        for (uint32_t cb : g_app_frame_cb) needs_core |= cb != 0;
        for (int b = 0; b < kAuxBuses; b++) needs_core |= g_aux_cb[b] || g_drc.aux_cb[b];
        bool took = needs_core && threads::ensure_core();
'''),
    ('''        threads::service_end();
        std::this_thread::sleep_until(next);
        auto now = std::chrono::steady_clock::now();
        if (now - next > std::chrono::milliseconds(30)) next = now;  // don't try to catch up after a stall
''', '''        threads::service_end();
        frame_stats(begun, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - begun).count());
        std::this_thread::sleep_until(next);
        auto now = std::chrono::steady_clock::now();
        if (now - next > std::chrono::milliseconds(9)) next = now;  // the level above decides how to catch up
'''),
    # voices that end or start anew
    ('''        uint32_t vpb = v.vpb;
        v = Voice{};
''', '''        uint32_t vpb = v.vpb;
        g_smooth[&v - g_voices] = Smooth{};
        v = Voice{};
'''),
    ('''    if (Voice* v = voice(arg(c, 0))) {
        v->acquired = false;
''', '''    if (Voice* v = voice(arg(c, 0))) {
        cut_voice(*v);
        v->acquired = false;
'''),
    ('''        v->state = arg(c, 1) & 0xFFFF;
''', '''        if (v->state == 1 && (arg(c, 1) & 0xFFFF) != 1) cut_voice(*v);
        v->state = arg(c, 1) & 0xFFFF;
'''),
    ('''    if (!v) return;
    v->format = ld16(o);
''', '''    if (!v) return;
    cut_voice(*v);
    v->format = ld16(o);
'''),
)

# ---------------------------------------------------------------- threads.cpp: FMOD's mixer
THREADS = (
    ('''    bool service = false;
    // statistics
''', '''    bool service = false;
    bool free_run = false;    // needs no emulated core (FMOD's mixer)
    // statistics
'''),
    ('''    if (!g_sched_on || t->holds_core) return;
    static std::once_flag tick;
''', '''    if (!g_sched_on || t->holds_core || t->free_run) return;
    static std::once_flag tick;
'''),
    ('''static CoreSched g_sched[3];
''', '''static CoreSched g_sched[3];
static std::atomic<uint32_t> g_mixer_sem{0};   // what FMOD's mixer thread waits for
static std::atomic<int64_t> g_mixer_woke{0};
'''),
    ('''    core_release(ht);
    {
        std::lock_guard<std::mutex> lk(ht->m);
        ht->exited = true;
''', '''    core_release(ht);
    if (ht->free_run) g_mixer_sem = 0;
    {
        std::lock_guard<std::mutex> lk(ht->m);
        ht->exited = true;
'''),
    ('''    uint32_t rv = 0;
    core_acquire(ht);
''', '''    uint32_t rv = 0;
    // FMOD's mixer (priority 1) makes all of the game's sound. The console switches to it at once; here it
    // would wait until the thread on its core enters a function or finishes reading a file. It guards its
    // data with mutexes, and the game never disables interrupts, so it runs beside its core instead.
    if (name.rfind("FMOD mixer", 0) == 0) {
        static const bool off = getenv("WWHD_NO_FREE_MIXER") != nullptr;
        ht->free_run = !off;
        ht->cpu.core = ht->core;
    }
    if (name.rfind("FMOD mixer", 0) == 0 || name.rfind("FMOD stream", 0) == 0) audio::thread_priority();
    core_acquire(ht);
'''),
    ('''#include "platform/sleep.h"
''', '''#include "platform/sleep.h"
#include "audio_out.h"
'''),
)

sub('# ---- audio\npatch(R + "hle/ax.cpp",\n', '# ---- audio (audio_edit.py)\npatch(R + "audio_out.cpp",\n' + "".join(tup(a, b) for a, b in OUT)
    + '      )\npatch(R + "audio_out.h",\n' + tup("int target_frames();", "int target_frames();\nuint32_t gaps();         // how often the queue ran empty\nvoid thread_priority();  // raises the calling thread to audio priority")
    + '      )\npatch(R + "hle/ax.cpp",\n' + "".join(tup(a, b) for a, b in AX))
sub('patch(R + "threads.cpp",\n', 'patch(R + "threads.cpp",\n' + "".join(tup(a, b) for a, b in THREADS))

# our semaphores (appended part). FMOD's mixer thread waits for one that System::update signals once per
# picture (FMOD_INIT_SYNCMIXERWITHUPDATE): with a picture of more than 60 to 100 ms its ring buffer (132 ms)
# ran out of new sound and played the old one again.
sub('''    st32(a + 0xC, (uint32_t)(n - 1));
    ret(c, (uint32_t)n);
}
HLE(coreinit, OSTryWaitSemaphore) {
''', '''    st32(a + 0xC, (uint32_t)(n - 1));
    ret(c, (uint32_t)n);
    if (t_self && t_self->free_run) {
        g_mixer_woke = std::chrono::steady_clock::now().time_since_epoch().count();
        g_mixer_sem = a;
    }
}
// called by the AX frame thread: wakes FMOD's mixer if the game has not done it for 20 ms
void swap_mixer_tick() {
    const uint32_t a = g_mixer_sem;
    const auto now = std::chrono::steady_clock::now();
    if (!a || now.time_since_epoch().count() - g_mixer_woke.load() < std::chrono::steady_clock::duration(std::chrono::milliseconds(20)).count()) return;
    HSem* s = g_sems.get(a);
    {
        std::lock_guard<std::mutex> lk(s->m);
        if (sem_count(a) != 0) return;
        st32(a + 0xC, 1);
    }
    s->cv.notify_all();
}
HLE(coreinit, OSTryWaitSemaphore) {
''')

open(P, "w", encoding="utf-8", newline="\n").write(s)
print("audio changes added to", P)
