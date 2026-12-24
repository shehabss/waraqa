package com.waraqa.pdf;

import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

/** Hands the files in cache/out to other apps (share, print), read only, nothing else. */
public class Files extends ContentProvider {
    static File dir(Context c) { File d = new File(c.getCacheDir(), "out"); d.mkdirs(); return d; }
    static Uri uri(File f) { return new Uri.Builder().scheme("content").authority("com.waraqa.pdf.files").appendPath(f.getName()).build(); }

    private File file(Uri u) throws FileNotFoundException {
        try {
            File d = dir(getContext()).getCanonicalFile(), f = new File(d, String.valueOf(u.getLastPathSegment())).getCanonicalFile();
            if (d.equals(f.getParentFile()) && f.isFile()) return f;
        } catch (IOException e) { /* below */ }
        throw new FileNotFoundException(String.valueOf(u));
    }
    @Override public boolean onCreate() { return true; }
    @Override public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException { return ParcelFileDescriptor.open(file(u), ParcelFileDescriptor.MODE_READ_ONLY); }
    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) {
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        try { File f = file(u); c.addRow(new Object[]{f.getName(), f.length()}); } catch (FileNotFoundException e) { /* empty */ }
        return c;
    }
    @Override public String getType(Uri u) { String n = String.valueOf(u.getLastPathSegment()); return n.endsWith(".png") ? "image/png" : n.endsWith(".txt") ? "text/plain" : "application/pdf"; }
    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
