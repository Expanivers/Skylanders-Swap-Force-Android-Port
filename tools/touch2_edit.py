"""One-off: touches outside the controls hit the picture (not the bars beside it); finger code on every
SDL host; WWHD_TEST_FINGERS feeds SDL finger events for tests."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
if "main_picture_point" not in t:
    t = t.replace("tx = f.x; ty = f.y;", "main_picture_point(f.x, f.y, tx, ty);")
    a = '''           "static SDL_FingerID touchFinger = 0, buttonFinger = 0;  // 0: none\\nstatic bool touchScreen = false;  // the finger is not on the small GamePad picture: the whole screen is the GamePad's\\n"),
'''
    assert t.count(a) == 1
    t = t.replace(a, '''           "static SDL_FingerID touchFinger = 0, buttonFinger = 0;  // 0: none\\nstatic bool touchScreen = false;  // the finger is not on the small GamePad picture: the main picture is the GamePad's\\n"
           "// a point of the window (0..1) on the main picture: a phone is wider than it, with bars beside it\\n"
           "static void main_picture_point(float nx, float ny, float& tx, float& ty) {\\n"
           "  float x = 0, y = 0, w = 1, h = 1;\\n"
           "  if (!gfx::main_picture(&x, &y, &w, &h)) { x = y = 0; w = h = 1; }\\n"
           "  tx = std::clamp((nx - x) / w, 0.0f, 1.0f);\\n"
           "  ty = std::clamp((ny - y) / h, 0.0f, 1.0f);\\n}\\n"),
          ("#ifdef __ANDROID__\\nstatic bool synthHeld", "#ifdef WWHD_SDL_HOST  // Android, and touch screens of PCs\\nstatic bool synthHeld"),
          ("#ifdef __ANDROID__\\n  if (finger_touch(event)) return true;\\n", "#ifdef WWHD_SDL_HOST\\n  if (finger_touch(event)) return true;\\n"),
          ("  for (;;) {\\n    SDL_Event event;\\n    while (SDL_PollEvent(&event)) {\\n      if (event.type == SDL_EVENT_QUIT) quit_game();\\n",
           "  for (;;) {\\n    test_fingers();\\n    SDL_Event event;\\n    while (SDL_PollEvent(&event)) {\\n      if (event.type == SDL_EVENT_QUIT) quit_game();\\n"),
          ("void run_main_loop() {\\n", r"""// tests: WWHD_TEST_FINGERS=from-to:x:y[:x2:y2],... puts a finger on the TV window (0..1) during those
// frames, moving to the second point if there is one. Goes through SDL's event queue like a real one.
static void test_fingers() {
  struct F { uint64_t a, b; float x, y, x2, y2; int state; };
  static std::vector<F> list = [] {
    std::vector<F> v;
    const char* e = getenv("WWHD_TEST_FINGERS");
    while (e && *e) {
      unsigned long long a, b; float x, y, x2, y2;
      const int n = sscanf(e, "%llu-%llu:%f:%f:%f:%f", &a, &b, &x, &y, &x2, &y2);
      if (n >= 4) v.push_back({a, b, x, y, n == 6 ? x2 : x, n == 6 ? y2 : y, 0});
      e = strchr(e, ',');
      if (e) ++e;
    }
    return v;
  }();
  const uint64_t now = render::frame_count();
  for (size_t i = 0; i < list.size(); i++) {
    F& f = list[i];
    if (f.state == 2 || now < f.a) continue;
    SDL_Event e{};
    e.tfinger.touchID = 1;
    e.tfinger.fingerID = 100 + i;
    e.tfinger.windowID = SDL_GetWindowID(R.tv.window);
    const float k = f.b > f.a ? std::min(1.0f, float(now - f.a) / float(f.b - f.a)) : 1.0f;
    e.tfinger.x = f.x + (f.x2 - f.x) * k;
    e.tfinger.y = f.y + (f.y2 - f.y) * k;
    e.type = f.state == 0 ? SDL_EVENT_FINGER_DOWN : now >= f.b ? SDL_EVENT_FINGER_UP : SDL_EVENT_FINGER_MOTION;
    if (e.type != SDL_EVENT_FINGER_MOTION)
      LOG("[touch] test finger %zu %s at %.3f %.3f (frame %llu)", i, f.state ? "up" : "down", e.tfinger.x, e.tfinger.y, (unsigned long long)now);
    SDL_PushEvent(&e);
    f.state = e.type == SDL_EVENT_FINGER_UP ? 2 : 1;
  }
}

void run_main_loop() {
"""),
''')
    open(P, "w", encoding="utf-8", newline="\n").write(t)
# the view button (backend) is in the top left corner: the menu button goes beside it
T = "C:/SwapPort/swap/runtime/src/overlay/touch_pad.cpp"
s = open(T, encoding="utf-8").read()
s = s.replace('{"Menu", 0, 0.08f, 0.07f, 0.045f, 3}', '{"Menu", 0, 0.24f, 0.07f, 0.045f, 3}')
open(T, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
