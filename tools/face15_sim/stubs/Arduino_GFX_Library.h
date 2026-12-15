#pragma once
// Host stub of the Arduino_GFX calls used by face_draw.h. Draws RGB565 into a
// plain buffer and counts draw calls that fall outside it (clip events).
#include <Arduino.h>
#include <vector>
#include <cstdlib>

class Arduino_GFX {
 public:
  int W, H; std::vector<uint16_t> fb; long clip = 0;
  uint16_t tc = 0xFFFF; int ts = 1, cx = 0, cy = 0;
  Arduino_GFX(int w, int h) : W(w), H(h), fb((size_t)w * h, 0) {}
  void px(int x, int y, uint16_t c) { if (x < 0 || y < 0 || x >= W || y >= H) { clip++; return; } fb[(size_t)y * W + x] = c; }
  void fillScreen(uint16_t c) { std::fill(fb.begin(), fb.end(), c); }
  void fillRect(int x, int y, int w, int h, uint16_t c) { for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) px(i, j, c); }
  void drawFastVLine(int x, int y, int h, uint16_t c) { for (int j = y; j < y + h; j++) px(x, j, c); }
  void drawFastHLine(int x, int y, int w, uint16_t c) { for (int i = x; i < x + w; i++) px(i, y, c); }
  void drawLine(int x0, int y0, int x1, int y1, uint16_t c) {
    int dx = abs(x1 - x0), sx = x0 < x1 ? 1 : -1, dy = -abs(y1 - y0), sy = y0 < y1 ? 1 : -1, e = dx + dy;
    for (;;) { px(x0, y0, c); if (x0 == x1 && y0 == y1) break; int e2 = 2 * e; if (e2 >= dy) { e += dy; x0 += sx; } if (e2 <= dx) { e += dx; y0 += sy; } }
  }
  void drawCircle(int x0, int y0, int r, uint16_t c) {
    for (int a = 0; a < 2000; a++) { double t = a * 6.283185307 / 2000; px(x0 + (int)lround(r * cos(t)), y0 + (int)lround(r * sin(t)), c); }
  }
  void fillCircle(int x0, int y0, int r, uint16_t c) { for (int j = -r; j <= r; j++) for (int i = -r; i <= r; i++) if (i * i + j * j <= r * r) px(x0 + i, y0 + j, c); }
  void fillRoundRect(int x, int y, int w, int h, int r, uint16_t c) {
    int mr = (w < h ? w : h) / 2; if (r > mr) r = mr;
    for (int j = 0; j < h; j++) for (int i = 0; i < w; i++) {
      int ddx = 0, ddy = 0;
      if (i < r) ddx = r - i; else if (i >= w - r) ddx = i - (w - r - 1);
      if (j < r) ddy = r - j; else if (j >= h - r) ddy = j - (h - r - 1);
      if (ddx * ddx + ddy * ddy <= r * r) px(x + i, y + j, c);
    }
  }
  void fillTriangle(int x0, int y0, int x1, int y1, int x2, int y2, uint16_t c) {
    int minx = std::min({x0, x1, x2}), maxx = std::max({x0, x1, x2}), miny = std::min({y0, y1, y2}), maxy = std::max({y0, y1, y2});
    auto e = [](int ax, int ay, int bx, int by, int x, int y) { return (bx - ax) * (y - ay) - (by - ay) * (x - ax); };
    for (int y = miny; y <= maxy; y++) for (int x = minx; x <= maxx; x++) {
      int a = e(x0, y0, x1, y1, x, y), b = e(x1, y1, x2, y2, x, y), d = e(x2, y2, x0, y0, x, y);
      if ((a >= 0 && b >= 0 && d >= 0) || (a <= 0 && b <= 0 && d <= 0)) px(x, y, c);
    }
  }
  void setTextColor(uint16_t c) { tc = c; }
  void setTextSize(int s) { ts = s; }
  void setCursor(int x, int y) { cx = x; cy = y; }
  void print(char ch) {  // 5x7 'z' approximation (glcdfont cell 6x8)
    static const uint8_t z[7] = {0, 0, 0x1F, 0x02, 0x04, 0x08, 0x1F};
    if (ch == 'z') for (int r = 0; r < 7; r++) for (int b = 0; b < 5; b++) if (z[r] & (0x10 >> b)) fillRect(cx + b * ts, cy + r * ts, ts, ts, tc);
    cx += 6 * ts;
  }
};
