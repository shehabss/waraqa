package com.waraqa.pdf;

import android.graphics.ColorMatrix;
import android.graphics.ColorMatrixColorFilter;

/** Colours of the sheet and of the bars around it. Each layer is a clear step from the next, also on weak screens. */
final class Skin {
    final int canvas, bar, card, raised, line, text, dim, accent, on, danger;
    final int ink, paper; final boolean flip, dark;
    Skin(int[] c, int ink, int paper, boolean flip, boolean dark) {
        canvas = c[0] | 0xFF000000; bar = c[1] | 0xFF000000; card = c[2] | 0xFF000000; raised = c[3] | 0xFF000000; line = c[4] | 0xFF000000;
        text = c[5] | 0xFF000000; dim = c[6] | 0xFF000000; danger = c[7] | 0xFF000000;
        accent = dark ? 0xFFB79BFF : 0xFF6A2BE0; on = dark ? 0xFF1D0C45 : 0xFFFFFFFF;
        this.ink = ink; this.paper = paper; this.flip = flip; this.dark = dark;
    }
    private static final int[] LIGHT = {0xCFD4DD, 0xFFFFFF, 0xF4F6F9, 0xE6EAF0, 0xBCC4D0, 0x141A24, 0x566175, 0xC62F2F},
        DARK = {0x101217, 0x22262F, 0x2C313C, 0x3B4250, 0x586173, 0xF1F3F8, 0xAEB7C7, 0xFF8080};
    static Skin of(int paper, boolean night) {
        switch (paper) {
            case 1: return new Skin(new int[]{0xDCCAA6, 0xEADBBB, 0xE8D7B3, 0xDAC59A, 0xB0966A, 0x2A2016, 0x6B5A40, 0xB0301F}, 0x2A2016, 0xF6E8CB, false, false);
            case 2: return new Skin(new int[]{0xAEB2B6, 0xC4C8CB, 0xC0C5C9, 0xAEB4B9, 0x83898F, 0x17181A, 0x474D54, 0xA82A2A}, 0x17181A, 0xD3D5D7, false, false);
            case 3: return new Skin(new int[]{0x101115, 0x2D3037, 0x383C45, 0x494E59, 0x646B78, 0xF0EEE8, 0xB7BCC6, 0xFF8080}, 0x24272C, 0xDDD9CF, true, true);
            case 4: return new Skin(new int[]{0x202226, 0x26282C, 0x303339, 0x42464E, 0x626771, 0xE6E2D9, 0xADB0B7, 0xFF7A7A}, 0x000000, 0xBDB8AE, true, true);
            default: return new Skin(night ? DARK : LIGHT, 0, 0xFFFFFF, false, night);
        }
    }
    /** What an empty page looks like. */
    int sheet() { return 0xFF000000 | (flip ? ink : paper); }
    /** Black turns into the ink colour and white into the paper colour; at night light and dark change places first, red stays red. */
    ColorMatrixColorFilter filter() {
        if (!flip && ink == 0 && paper == 0xFFFFFF) return null;
        ColorMatrix m = new ColorMatrix();
        if (flip) {
            float r = -.598f, g = -1.174f, b = -.228f;
            m.set(new float[]{1 + r, g, b, 0, 255, r, 1 + g, b, 0, 255, r, g, 1 + b, 0, 255, 0, 0, 0, 1, 0});
        }
        float[] t = new float[20];
        for (int k = 0; k < 3; k++) { int s = 16 - 8 * k, a = ink >> s & 255, z = paper >> s & 255; t[k * 5 + k] = (z - a) / 255f; t[k * 5 + 4] = a; }
        t[18] = 1;
        m.postConcat(new ColorMatrix(t));
        return new ColorMatrixColorFilter(m);
    }
}
