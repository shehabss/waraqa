import sys; sys.path.insert(0,"."); import pymupdf as fitz, time
from sonic import objects as O
D=sys.argv[1]; fails=[]
def ck(n,ok,x=""): print("PASS" if ok else "FAIL",n,"" if ok else x); ok or fails.append(n)
def px(p,x,y,z=2): return p.get_pixmap(matrix=fitz.Matrix(z,z)).pixel(int(x*z),int(y*z))
def words(p,r): return " ".join(w[4] for w in p.get_text("words",clip=(fitz.Rect(r)*p.derotation_matrix).normalize()))
for rot in (0,90):
    d=fitz.open(f"{D}/s{rot}.pdf"); p=d[0]; M=p.rotation_matrix; T=lambda *r: tuple((fitz.Rect(r)*M).normalize())
    t=time.perf_counter(); f=O.find(fitz,d,p); print(rot,round((time.perf_counter()-t)*1000,1),"ms",[(k,tuple(round(v) for v in r)) for k,r in f])
    has=lambda r,k: any(a==k and max(abs(u-v) for u,v in zip(b,T(*r)))<2 for a,b in f)
    ck(f"{rot} finds pictures, table",has((60,90,210,190),"image") and has((300,90,450,190),"image") and has((59.5,249.5,360.5,350.5),"group"))
    full=p.get_text(); n=len(p.get_text("words"))
    ck("empty spot",O.move(fitz,d,0,T(460,600,560,700),T(0,0,100,100)) is False)
    ck("move pic",O.move(fitz,d,0,T(60,90,210,190),T(60,600,210,700),"image")); p=d[0]; m2=lambda x,y: fitz.Point(x,y)*M
    c=px(p,*m2(65,95)); ck("old place shows background",c[2]>c[0] and min(c)>240,c); ck("pic at new place",px(p,*m2(65,605))==(255,99,71),px(p,*m2(65,605)))
    ck("caption stayed",words(p,T(60,90,210,105))=="caption over A",words(p,T(60,90,210,105))); ck("other pic untouched",px(p,*m2(305,95))==(135,206,235))
    ck("move table",O.move(fitz,d,0,T(55,245,365,355),T(200,700,510,810))); p=d[0]
    ck("table text moved once",words(p,T(200,700,510,811)).split()==[f"r{r}c{c}" for r in range(4) for c in range(3)],words(p,T(200,700,510,811))); ck("old table gone",words(p,T(55,245,365,355))=="" and len(p.get_text("words"))==n,len(p.get_text("words")))
    ck("table fill moved",px(p,*m2(300,707))[1]>px(p,*m2(300,707))[0]+15,px(p,*m2(300,707))); ck("paragraph stays",words(p,T(55,400,400,425)).startswith("Paragraph under"))
    ck("again: moved table twice, bigger",O.move(fitz,d,0,T(198,698,512,812),T(20,230,334*1.0+20,344))); p=d[0]; ck("still one copy",len(p.get_text("words"))==n and "r3c2" in words(p,T(20,230,360,350)),words(p,T(20,230,360,350)))
    img=[r for k,r in O.find(fitz,d,p) if k=="image"]; ck("resize pic in form",any(O.move(fitz,d,0,r,tuple(v if i<2 else v+40 for i,v in enumerate(r)),"image") for r in img if abs((fitz.Rect(r)*p.derotation_matrix).x0-352)<3)); p=d[0]
    ck("form text stays",words(p,T(430,440,530,480))=="in form",words(p,T(430,440,530,480)))
    ck("partial line of runs",O.move(fitz,d,0,T(84,680,113,698),None) in (True,)); p=d[0]; print("  after deleting 'line':",repr(words(p,T(50,675,200,700)))) 
    O.move(fitz,d,0,T(60,580,180,645),None); 
    d.save(f"{D}/o{rot}.pdf",garbage=3,deflate=True); d2=fitz.open(f"{D}/o{rot}.pdf"); d2[0].get_pixmap(dpi=80).save(f"{D}/o{rot}.png")
# scan with invisible text
d=fitz.open(f"{D}/s0.pdf"); pm=d[0].get_pixmap(dpi=150); s=fitz.open(); p=s.new_page(); p.insert_image(p.rect,pixmap=pm); p.insert_text((66,267),"r0c0",render_mode=3)
ck("scan: no hover target",O.find(fitz,s,p)==[]); ck("scan cut",O.move(fitz,s,0,(55,245,365,355),(55,600,365,710))); p=s[0]
ck("scan moved with its hidden text","r0c0" in words(p,(55,600,365,710)) and words(p,(55,245,365,355))=="" ,p.get_text()); ck("scan old white",px(p,200,300)==(255,255,255)); a=px(p,300,607); ck("scan pixels there",a[1]>a[0]+10,a)
# cropped page
d=fitz.open(f"{D}/s0.pdf"); d[0].set_cropbox(fitz.Rect(40,50,560,800)); d=fitz.open("pdf",d.tobytes()); p=d[0]; f=O.find(fitz,d,p); ck("crop box",O.move(fitz,d,0,(20,40,170,140),(20,560,170,660),"image")); ck("crop box place",px(d[0],25,565)==(255,99,71),(px(d[0],25,565),f))
if len(sys.argv)>2:
    d=fitz.open(sys.argv[2]); p=d[0]; t=time.perf_counter(); f=O.find(fitz,d,p); print("cad find",round(time.perf_counter()-t,2),"s",len(f)); t=time.perf_counter(); print(O.move(fitz,d,0,(400,400,700,600),(1200,900,1500,1100)),"cad move",round(time.perf_counter()-t,2),"s")
print("FAILS",fails)

# the same thing moved and stretched again and again: nothing may pile up in the file
import random, pymupdf
for kind in ("image", "area"):
    d = pymupdf.open()
    p = d.new_page(width=600, height=800)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 30, 20), False)
    for n, r in enumerate(((60, 100, 260, 233), (300, 300, 450, 400))):
        pix.clear_with(90 + 80 * n)
        p.insert_image(pymupdf.Rect(r), pixmap=pix)
    rnd, b, size, t0 = random.Random(4), pymupdf.Rect(300, 300, 450, 400), [], time.perf_counter()
    for i in range(24):
        x, y = 60 + rnd.random() * 200, 280 + rnd.random() * 200
        n = (pymupdf.Rect(x, y, x + b.width, y + b.height), pymupdf.Rect(b.x0, b.y0, b.x0 + 60 + rnd.random() * 260, b.y1), pymupdf.Rect(b.x0, b.y0, b.x1, b.y0 + 50 + rnd.random() * 230))[i % 3]
        assert O.move(pymupdf, d, 0, b, n, kind)
        b = n
        got = [pymupdf.Rect(k["bbox"]) for k in d[0].get_image_info()]
        assert len(got) == 2 and max(abs(v - w) for v, w in zip(got[-1], n)) < .1, (kind, i, got, n)
        size.append(len(d.tobytes(garbage=3, deflate=True)))
    assert size[-1] < size[2] + 2500 and time.perf_counter() - t0 < 6, (kind, size)
    print("moved 24 times", kind, size[0], "->", size[-1])
