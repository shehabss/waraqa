"""Builds "Waraqa.apk" with Google's own tools and nothing else. Tools live in C:/AndroidTools (Java, Android SDK, MuPDF for Android)."""
import glob, os, re, secrets, shutil, struct, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); A = "C:/AndroidTools"; OUT = A + "/build"
JDK = glob.glob(A + "/jdk/jdk-*")[0]; BT = A + "/sdk/build-tools/36.1.0"; PLAT = A + "/sdk/platforms/android-36/android.jar"; JAR = A + "/aar/classes.jar"
ABIS = ("arm64-v8a", "x86_64") if "--emulator" in sys.argv else ("arm64-v8a",)
VERSION = re.search(r'VERSION = "([\d.]+)"', open(HERE + "/src/com/waraqa/pdf/Main.java", encoding="utf8").read())[1]
env = {**os.environ, "JAVA_HOME": JDK, "PATH": JDK + "/bin;" + os.environ["PATH"]}


def run(*a):
    r = subprocess.run(a, env=env, capture_output=True, text=True, encoding="utf8", errors="replace", shell=a[0].endswith(".bat"))
    if r.returncode: sys.exit("\n".join((" ".join(map(str, a[:3])), r.stdout[-6000:], r.stderr[-6000:])))
    return r.stdout


def thin_lines(path, abi):
    """MuPDF for Android has no switch for the thinnest line it draws, and CAD hairlines fade to nothing.
    Its small function that answers "how thin may a line be" is changed here to always answer: one pixel."""
    b = bytearray(open(path, "rb").read())
    shoff, = struct.unpack_from("<Q", b, 0x28); n, = struct.unpack_from("<H", b, 0x3C)
    sec = [struct.unpack_from("<IIQQQQIIQQ", b, shoff + 64 * i) for i in range(n)]
    dyn = next(s for s in sec if s[1] == 11); names = sec[dyn[6]]; at = None
    for o in range(dyn[4], dyn[4] + dyn[5], 24):
        nm, _, _, _, val, size = struct.unpack_from("<IBBHQQ", b, o)
        s = names[4] + nm
        if b[s:b.index(0, s)] == b"fz_rasterizer_graphics_min_line_width": at = val, size; break
    phoff, = struct.unpack_from("<Q", b, 0x20); pn, = struct.unpack_from("<H", b, 0x38)
    for i in range(pn):
        t, _, off, va, _, fs, _, _ = struct.unpack_from("<IIQQQQQQ", b, phoff + 56 * i)
        if t == 1 and va <= at[0] < va + fs: at = at[0] - va + off, at[1]; break
    o, size = at
    if abi == "arm64-v8a":
        assert size == 8 and b[o + 4:o + 8] == bytes.fromhex("c0035fd6"), b[o:o + 8].hex()
        b[o:o + 8] = struct.pack("<II", 0x1E2E1000, 0xD65F03C0)                          # fmov s0, #1.0 ; ret
    else:
        assert size == 6 and b[o + 5] == 0xC3 and all(x in (0xCC, 0x90, 0x66, 0x2E, 0x0F, 0x1F, 0x84, 0) for x in b[o + 6:o + 16]), b[o:o + 16].hex()
        b[o:o + 10] = bytes.fromhex("b80000803f660f6ec0c3")                              # mov eax, 1.0f ; movd xmm0, eax ; ret
    return bytes(b)


shutil.rmtree(OUT, ignore_errors=True); [os.makedirs(f"{OUT}/{d}") for d in ("gen", "cls", "dex")]
run(BT + "/aapt2.exe", "compile", "--dir", HERE + "/res", "-o", OUT + "/res.zip")
run(BT + "/aapt2.exe", "link", "-I", PLAT, "--manifest", HERE + "/AndroidManifest.xml", "--java", OUT + "/gen", "-o", OUT + "/a.apk", "--version-code", str(sum(int(n) * 100 ** (2 - i) for i, n in enumerate(VERSION.split(".")))), "--version-name", VERSION, OUT + "/res.zip")
src = glob.glob(HERE + "/src/**/*.java", recursive=True) + glob.glob(OUT + "/gen/**/*.java", recursive=True)
run(JDK + "/bin/javac.exe", "-encoding", "UTF-8", "-source", "11", "-target", "11", "-nowarn", "-Xlint:-options", "-cp", PLAT + ";" + JAR, "-d", OUT + "/cls", *src)
run(JDK + "/bin/jar.exe", "cf", OUT + "/app.jar", "-C", OUT + "/cls", ".")
run(BT + "/d8.bat", "--release", "--min-api", "29", "--lib", PLAT, "--output", OUT + "/dex", OUT + "/app.jar", JAR)
with zipfile.ZipFile(OUT + "/a.apk", "a", zipfile.ZIP_DEFLATED) as z:
    z.write(OUT + "/dex/classes.dex", "classes.dex")
    for abi in ABIS: z.writestr(zipfile.ZipInfo(f"lib/{abi}/libmupdf_java.so"), thin_lines(f"{A}/aar/jni/{abi}/libmupdf_java.so", abi), zipfile.ZIP_STORED)
run(BT + "/zipalign.exe", "-f", "-P", "16", "4", OUT + "/a.apk", OUT + "/b.apk")
K = A + "/key"; os.makedirs(K, exist_ok=True)                                           # the same key must sign every later version, or phones refuse the update
if not os.path.exists(K + "/waraqa.jks"):
    open(K + "/pass.txt", "w").write(secrets.token_hex(16))
    run(JDK + "/bin/keytool.exe", "-genkeypair", "-keystore", K + "/waraqa.jks", "-storepass:file", K + "/pass.txt", "-alias", "waraqa", "-keyalg", "RSA", "-keysize", "3072", "-validity", "12000", "-dname", "CN=Waraqa")
apk = OUT + "/Waraqa-emulator.apk" if len(ABIS) > 1 else os.path.dirname(HERE) + "/Waraqa.apk"
run(BT + "/apksigner.bat", "sign", "--v4-signing-enabled", "false", "--ks", K + "/waraqa.jks", "--ks-pass", "file:" + K + "/pass.txt", "--out", apk, OUT + "/b.apk")
print(run(BT + "/apksigner.bat", "verify", "-v", apk).splitlines()[0], apk, round(os.path.getsize(apk) / 1e6, 1), "MB")
