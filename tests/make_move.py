import pymupdf as fitz, sys, io
from PIL import Image, ImageDraw
def pic(c, t):
    im = Image.new("RGB", (300, 200), c); d = ImageDraw.Draw(im); d.ellipse((60, 30, 240, 170), fill="white"); d.text((130, 95), t, fill="black"); b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
def make(out, rot=0):
    d = fitz.open(); p = d.new_page()
    p.draw_rect(p.rect, color=None, fill=(.96, .97, 1))                      # page background
    p.insert_text((60, 60), "Title stays here", fontsize=20)
    p.insert_image(fitz.Rect(60, 90, 210, 190), stream=pic("tomato", "PIC A"))
    p.insert_image(fitz.Rect(300, 90, 450, 190), stream=pic("skyblue", "PIC B"))
    p.insert_text((70, 100), "caption over A", fontsize=9)
    sh = p.new_shape()                                                       # table
    for i in range(5): sh.draw_line((60, 250 + 25 * i), (360, 250 + 25 * i))
    for i in range(4): sh.draw_line((60 + 100 * i, 250), (60 + 100 * i, 350))
    sh.finish(color=(0, 0, 0), width=1)
    sh.draw_rect((60, 250, 360, 275)); sh.finish(fill=(.8, .9, .8), color=(0, 0, 0)); sh.commit()
    for r in range(4):
        for c in range(3): p.insert_text((66 + 100 * c, 267 + 25 * r), f"r{r}c{c}", fontsize=11)
    f = fitz.open(); q = f.new_page(width=200, height=100); q.insert_image(fitz.Rect(20, 10, 100, 60), stream=pic("gold", "PIC C")); q.insert_text((110, 40), "in form", fontsize=12)
    p.show_pdf_page(fitz.Rect(330, 420, 530, 520), f, 0)
    p.insert_text((60, 420), "Paragraph under the table, not touched.", fontsize=11)
    # clipped + scaled image, like Word writes it
    x = p.get_images()[0][7]
    c = f"q 60 200 120 60 re W n q 150 0 0 100 50 180 cm /{x} Do Q Q\nBT /helv 12 Tf 60 150 Td (same ) Tj (line ) Tj (run) Tj ET\n".encode()
    n = d.get_new_xref(); d.update_object(n, "<<>>"); d.update_stream(n, c); fitz.TOOLS._insert_contents(p, c, True)
    if rot: p.set_rotation(rot)
    d.save(out)
for r in (0, 90): make(f"{sys.argv[1]}/s{r}.pdf", r)
