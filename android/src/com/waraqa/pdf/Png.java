package com.waraqa.pdf;

import android.graphics.Bitmap;
import java.io.*;
import java.nio.ByteBuffer;
import java.util.zip.*;

/** Writes a PNG row by row. */
final class Png implements Closeable {
    private final DataOutputStream out;
    private final Deflater z = new Deflater(3);
    private final byte[] buf = new byte[1 << 16];
    private final int w;

    Png(OutputStream o, int w, int h, int dpi) throws IOException {
        this.w = w;
        out = new DataOutputStream(new BufferedOutputStream(o, 1 << 16));
        out.write(new byte[]{(byte) 137, 80, 78, 71, 13, 10, 26, 10});
        chunk("IHDR", ByteBuffer.allocate(13).putInt(w).putInt(h).put(new byte[]{8, 2, 0, 0, 0}).array(), 13);
        int m = Math.round(dpi / .0254f);
        chunk("pHYs", ByteBuffer.allocate(9).putInt(m).putInt(m).put((byte) 1).array(), 9);
    }
    private void chunk(String t, byte[] d, int n) throws IOException {
        CRC32 c = new CRC32();
        byte[] k = t.getBytes("US-ASCII");
        c.update(k); c.update(d, 0, n);
        out.writeInt(n); out.write(k); out.write(d, 0, n); out.writeInt((int) c.getValue());
    }
    void rows(Bitmap b) throws IOException {
        int h = b.getHeight(), s = b.getRowBytes();
        ByteBuffer px = ByteBuffer.allocate(s * h);
        b.copyPixelsToBuffer(px);
        byte[] a = px.array(), line = new byte[1 + w * 3];
        line[0] = 1;                                     // each pixel as the difference from the one before it
        for (int y = 0; y < h; y++) {
            int i = y * s, o = 1; byte r = 0, g = 0, bl = 0;
            for (int x = 0; x < w; x++, i += 4) {
                line[o++] = (byte) (a[i] - r); line[o++] = (byte) (a[i + 1] - g); line[o++] = (byte) (a[i + 2] - bl);
                r = a[i]; g = a[i + 1]; bl = a[i + 2];
            }
            z.setInput(line);
            while (!z.needsInput()) push();
        }
    }
    private void push() throws IOException { int n = z.deflate(buf); if (n > 0) chunk("IDAT", buf, n); }
    @Override public void close() throws IOException {
        z.finish();
        while (!z.finished()) push();
        z.end();
        chunk("IEND", new byte[0], 0);
        out.close();
    }
}
