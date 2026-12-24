package com.waraqa.pdf;

import android.graphics.*;
import com.artifex.mupdf.fitz.StructuredText;
import java.util.*;

/** The letters of one page in reading order, with their places. Selecting works by letters, so Arabic loses none at the ends. */
final class Letters {
    final int n; private final int[] c, line; private final float[] box; final float gap;        // gap: usual distance between two lines, 0 if unknown

    Letters(StructuredText t) {
        StructuredText.TextBlock[] bs = t.getBlocks();
        int k = 0, l = 0;
        for (int i = 0; bs != null && i < bs.length; i++) for (int j = 0; bs[i].lines != null && j < bs[i].lines.length; j++) k += bs[i].lines[j].chars == null ? 0 : bs[i].lines[j].chars.length;
        c = new int[k]; line = new int[k]; box = new float[k * 4]; k = 0;
        List<Float> d = new ArrayList<>(); float was = -1;
        for (int i = 0; bs != null && i < bs.length; i++) for (int j = 0; bs[i].lines != null && j < bs[i].lines.length; j++, l++) {
            StructuredText.TextLine q = bs[i].lines[j];
            if (q.bbox != null) { float y = q.bbox.y1 - was; if (was >= 0 && y > 4 && y < 80) d.add(y); was = q.bbox.y1; }
            for (int m = 0; q.chars != null && m < q.chars.length; m++) {
                com.artifex.mupdf.fitz.Rect r = q.chars[m].quad.toRect();
                c[k] = q.chars[m].c; line[k] = l; box[k * 4] = r.x0; box[k * 4 + 1] = r.y0; box[k * 4 + 2] = r.x1; box[k * 4 + 3] = r.y1; k++;
            }
        }
        n = k; Collections.sort(d); gap = d.size() > 2 ? d.get(d.size() / 2) : 0;
    }
    /** The letter nearest to a point, or -1 if none is within reach. */
    int near(float x, float y, float reach) {
        int b = -1; float best = reach;
        for (int i = 0; i < n; i++) {
            if (Character.isWhitespace(c[i])) continue;
            float dx = Math.max(0, Math.max(box[i * 4] - x, x - box[i * 4 + 2])), dy = Math.max(0, Math.max(box[i * 4 + 1] - y, y - box[i * 4 + 3])), d = dx + dy * 3;
            if (d < best || b < 0 && d <= reach) { best = d; b = i; }
        }
        return b;
    }
    /** Whole words from one letter to another: {first, last}. */
    int[] words(int a, int b) {
        int i = Math.min(a, b), j = Math.max(a, b);
        while (i > 0 && line[i - 1] == line[i] && !Character.isWhitespace(c[i - 1])) i--;
        while (j < n - 1 && line[j + 1] == line[j] && !Character.isWhitespace(c[j + 1])) j++;
        return new int[]{i, j};
    }
    RectF[] boxes(int[] w) {
        List<RectF> l = new ArrayList<>(); int was = -1;
        for (int i = w[0]; i <= w[1]; i++) {
            RectF r = new RectF(box[i * 4], box[i * 4 + 1], box[i * 4 + 2], box[i * 4 + 3]);
            if (line[i] == was) l.get(l.size() - 1).union(r); else l.add(r);
            was = line[i];
        }
        return l.toArray(new RectF[0]);
    }
    String text(int[] w) {
        StringBuilder b = new StringBuilder();
        for (int i = w[0]; i <= w[1]; i++) { if (i > w[0] && line[i] != line[i - 1]) b.append('\n'); b.appendCodePoint(c[i]); }
        return b.toString().trim();
    }
}
