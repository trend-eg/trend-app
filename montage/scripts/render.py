"""Montage renderer: rapid speaker intro -> title motion graphic -> chapters of best shots -> end card.
Usage: python3 render.py SRC OUT_VIDEO [--preview]"""
import sys, json, subprocess, math, random
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SRC, OUT = sys.argv[1], sys.argv[2]
PREVIEW = '--preview' in sys.argv
W, H, FPS = (960, 540, 30) if PREVIEW else (1920, 1080, 30)
BPM = 128
B = 60 / BPM
FONT_B = '/usr/share/fonts/truetype/noto/NotoKufiArabic-Bold.ttf'
FONT_R = '/usr/share/fonts/truetype/noto/NotoKufiArabic-Regular.ttf'
FONT_N = '/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf'
GOLD = (212, 175, 55)
RED = (206, 17, 38)
random.seed(7)

# ---------------- timeline ----------------
# (src_start, beats, speed, kind)
intro = []
for times, beats in [((575.5, 585.0, 594.0, 609.5), 2), ((578.0, 587.0, 596.0, 612.0), 1),
                     ((581.0, 589.0, 598.0, 622.0), 0.5)]:
    for t in times:
        intro.append((t, beats, 1.0, 'intro'))
hero = [(177.3, 8, 1.0, 'hero'), (670.7, 8, 0.75, 'hero')]  # walking (2:57) then handshake (11:11)  # handshake moment at 11:11-11:13
title = [(517.5, 8, 0.6, 'title')]
ch1 = [(23.5, 4, 1, 'c'), (29.5, 4, 1, 'c'), (32.6, 4, 1, 'c'), (112.0, 4, 1, 'c'), (147.5, 4, 1.3, 'c'), (158.0, 4, 1, 'c')]
ch2 = [(164.5, 4, 1.5, 'c'), (184.0, 4, 1, 'c'), (291.0, 4, 1.2, 'c'), (266.0, 4, 1.5, 'c'), (318.0, 4, 1.5, 'c')]
ch3 = [(421.5, 4, 1, 'c'), (442.0, 4, 1, 'c'), (457.5, 4, 1, 'c'), (472.0, 4, 1, 'c'), (476.0, 4, 1, 'c'),
       (534.0, 4, 1.2, 'c'), (554.0, 4, 1.5, 'c')]
ch4 = [(574.0, 4, 1, 'c'), (585.5, 4, 1, 'c'), (594.5, 4, 1, 'c')]
ch5 = [(600.6, 4, 1, 'c'), (621.5, 4, 1, 'c'), (635.0, 4, 1, 'c'), (650.0, 4, 1, 'c'), (661.0, 4, 1, 'c')]
outro = [(686.4, 4, 1, 'c'), (690.6, 8, 0.6, 'end')]
chapters = [('01', 'الاستقبال', 'فرحة حفظة كتاب الله', ch1),
            ('02', 'حضور القيادات', 'استقبال الضيوف والقيادات', ch2),
            ('03', 'لحظات التكريم', 'تكريم أبطال القرآن الكريم', ch3),
            ('04', 'الكلمات', 'كلمات ضيوف الحفل', ch4),
            ('05', 'الفقرات الفنية', 'فقرات وطنية مبهجة', ch5)]

clips = intro + hero + title
chapter_marks = []  # (start_beat, num, name, sub)
for num, name, sub, lst in chapters:
    chapter_marks.append((sum(c[1] for c in clips), num, name, sub))
    clips += lst
outro_beat = sum(c[1] for c in clips)
clips += outro
TOTAL_BEATS = sum(c[1] for c in clips)

# keep clips inside clean shots (source has dissolves at shot edges)
shots = json.load(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), 'shots.json')))
def fit(s, need):
    for a, b in shots:
        if a - 0.5 <= s <= b:
            lo, hi = a + 0.4, b - 0.4
            if s < lo: s = lo
            if s + need > hi: s = max(lo, hi - need)
            return s
    return s
clips = [(fit(s, bt * B * sp + 0.1), bt, sp, k) for s, bt, sp, k in clips]

# ---------------- text graphics ----------------
def font(path, size):
    return ImageFont.truetype(path, int(size * W / 1920), layout_engine=ImageFont.Layout.RAQM)

def text_img(txt, fnt, fill=(255, 255, 255), shadow=True, stroke=0):
    d = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
    bb = d.textbbox((0, 0), txt, font=fnt, direction='rtl', language='ar', stroke_width=stroke)
    pad = int(30 * W / 1920)
    w, h = bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad
    im = Image.new('RGBA', (w, h))
    if shadow:
        sh = Image.new('RGBA', (w, h))
        ImageDraw.Draw(sh).text((pad - bb[0], pad - bb[1] + 4), txt, font=fnt, fill=(0, 0, 0, 200), direction='rtl', language='ar')
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(8 * W / 1920)))
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), txt, font=fnt, fill=fill + (255,), direction='rtl', language='ar',
                            stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    return np.array(im).astype(np.float32) / 255

def paste(frame, rgba, cx, cy, alpha=1.0, clip_frac=None, from_right=True):
    """alpha-composite rgba (float 0..1) centred at cx,cy; clip_frac reveals a fraction (RTL wipe)."""
    if alpha <= 0: return
    h, w = rgba.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    src = rgba
    if clip_frac is not None:
        cw = int(w * max(0, min(1, clip_frac)))
        if cw <= 0: return
        if from_right:
            src = rgba[:, w - cw:]; x0 += w - cw
        else:
            src = rgba[:, :cw]
    h, w = src.shape[:2]
    fx0, fy0 = max(0, x0), max(0, y0)
    fx1, fy1 = min(W, x0 + w), min(H, y0 + h)
    if fx1 <= fx0 or fy1 <= fy0: return
    s = src[fy0 - y0:fy1 - y0, fx0 - x0:fx1 - x0]
    a = s[..., 3:4] * alpha
    reg = frame[fy0:fy1, fx0:fx1]
    reg[:] = reg * (1 - a) + s[..., :3] * 255 * a

def ease_out(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def ease_io(x): x = max(0, min(1, x)); return 3 * x * x - 2 * x * x * x

T_KICK = text_img('حزب حماة الوطن', font(FONT_B, 46), GOLD)
T_TITLE1 = text_img('حفل تكريم', font(FONT_B, 96))
T_TITLE2 = text_img('حفظة القرآن الكريم', font(FONT_N, 150), (255, 255, 255))
T_END1 = text_img('حفظة القرآن الكريم', font(FONT_N, 120))
T_END2 = text_img('فخر مصر ومستقبلها', font(FONT_B, 54), GOLD)
T_END3 = text_img('حزب حماة الوطن', font(FONT_R, 40), (230, 230, 230))
CH = {num: (text_img(num, font(FONT_B, 64), GOLD), text_img(name, font(FONT_B, 58)), text_img(sub, font(FONT_R, 30), (225, 225, 225)))
      for _, num, name, sub in chapter_marks}

def flag_bar(frame, y, prog, height):
    """Egypt tricolour line sweeping from the right."""
    L = int(W * 0.30 * ease_out(prog))
    if L <= 0: return
    x1 = W - int(W * 0.06); x0 = x1 - L
    for i, c in enumerate([RED, (255, 255, 255), (20, 20, 20)]):
        frame[y + i * height:y + (i + 1) * height, x0:x1] = c

def draw_lines(frame, cy, prog, color=GOLD, half=0.32, thick=3):
    L = int(W * half * ease_out(prog))
    if L <= 0: return
    t = max(1, int(thick * W / 1920))
    cv2.line(frame, (W // 2 - L, cy), (W // 2 + L, cy), color, t, cv2.LINE_AA)

# particles for title / end card
PART = [(random.random(), random.random(), random.uniform(1.5, 4), random.uniform(0.02, 0.07), random.random() * 6.28) for _ in range(90)]
def particles(frame, t, strength=1.0):
    ov = np.zeros_like(frame)
    for px, py, r, sp, ph in PART:
        x = int((px + 0.01 * math.sin(t + ph)) * W)
        y = int(((py - sp * t) % 1.0) * H)
        tw = 0.5 + 0.5 * math.sin(t * 3 + ph)
        cv2.circle(ov, (x, y), max(1, int(r * W / 1920)), tuple(int(c * tw) for c in GOLD), -1, cv2.LINE_AA)
    ov = cv2.GaussianBlur(ov, (0, 0), 1.2 * W / 1920 + 0.5)
    frame += ov * strength

# ---------------- grading ----------------
yy, xx = np.mgrid[0:H, 0:W]
VIG = (1 - 0.45 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) ** 1.4).clip(0.35, 1)[..., None].astype(np.float32)
lut = np.clip(255 * (0.5 + 1.12 * (np.arange(256) / 255 - 0.5)) + 3, 0, 255).astype(np.uint8)
def grade(img):
    img = cv2.LUT(img, lut)
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.18, 0, 255)
    img = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)
    return img * VIG

def transform(img, z, ox, oy, rot=0):
    M = cv2.getRotationMatrix2D((W / 2 + ox, H / 2 + oy), rot, z)
    M[0, 2] -= ox; M[1, 2] -= oy
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

def rgb_split(img, k):
    k = int(k)
    if k < 1: return img
    out = img.copy()
    out[:, k:, 0] = img[:, :-k, 0]
    out[:, :-k, 2] = img[:, k:, 2]
    return out

# ---------------- decode ----------------
def read_clip(s, n_src):
    cmd = ['ffmpeg', '-v', 'error', '-ss', f'{s:.3f}', '-i', SRC, '-frames:v', str(n_src), '-vf', f'scale={W}:{H}',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    raw = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)

enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                        '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast' if PREVIEW else 'medium', '-crf', '18',
                        '-pix_fmt', 'yuv420p', OUT], stdin=subprocess.PIPE)

frame_no = 0
beat_cursor = 0.0
events = []  # for audio: (time, kind)
bars = 0.0  # letterbox amount
for ci, (s, beats, speed, kind) in enumerate(clips):
    t0 = beat_cursor * B
    n_out = int(round((beat_cursor + beats) * B * FPS)) - int(round(t0 * FPS))
    src = read_clip(s, int(n_out * speed) + 3)
    dur = n_out / FPS
    is_ch_start = any(abs(beat_cursor - m[0]) < 1e-6 for m in chapter_marks)
    events.append((t0, kind, is_ch_start))
    seed = random.Random(ci)
    drift_dir = seed.choice([-1, 1])
    ox, oy = seed.uniform(-0.03, 0.03) * W, seed.uniform(-0.02, 0.02) * H
    for i in range(n_out):
        t = i / FPS
        gt = t0 + t
        fi = i * speed
        a, b_ = int(fi), min(int(fi) + 1, len(src) - 1)
        a = min(a, len(src) - 1)
        fr = src[a] if fi == int(fi) or a == b_ else cv2.addWeighted(src[a], 1 - (fi - a), src[b_], fi - a, 0)
        img = grade(fr)
        # camera motion
        if kind == 'intro':
            z = 1.10 + 0.18 * (1 - ease_out(t / 0.18)) + 0.05 * t / dur
            sh = (1 - ease_out(t / 0.25)) * 18 * W / 1920
            img = transform(img, z, seed.uniform(-1, 1) * sh, seed.uniform(-1, 1) * sh, rot=(1 - ease_out(t / 0.2)) * seed.uniform(-2, 2))
            img = rgb_split(img, (1 - ease_out(t / 0.2)) * 14 * W / 1920)
        elif kind in ('title', 'end'):
            z = 1.04 + 0.07 * t / dur
            img = transform(img, z, 0, 0)
            img = cv2.GaussianBlur(img, (0, 0), 6 * W / 1920 * (0.4 + 0.6 * ease_out(t / 1.0)))
            img *= 0.45
        else:
            punch = 0.10 * (1 - ease_out(t / 0.28))
            drift = 0.06 * (t / dur if drift_dir > 0 else 1 - t / dur)
            img = transform(img, 1.06 + drift + punch, ox * t / dur, oy * t / dur)
            img = rgb_split(img, (1 - ease_out(t / 0.12)) * 8 * W / 1920)
        # flashes
        if kind == 'intro' or is_ch_start or kind in ('title', 'end', 'hero'):
            fl = 1 - ease_out(t / (0.12 if kind == 'intro' else 0.3))
            img = img * (1 - 0.85 * fl) + 255 * 0.85 * fl
        # light leak on chapter starts
        if is_ch_start and t < 0.8:
            leak = np.zeros_like(img)
            cx = int(W * (1.1 - 1.4 * t / 0.8))
            cv2.circle(leak, (cx, H // 3), int(W * 0.35), (255, 150, 60), -1)
            leak = cv2.GaussianBlur(leak, (0, 0), W * 0.08)
            img = np.clip(img + leak * 0.55 * math.sin(math.pi * t / 0.8), 0, 255)

        # ---- motion graphics ----
        if kind == 'title':
            particles(img, gt, 1.0)
            draw_lines(img, int(H * 0.30), (t - 0.15) / 0.6)
            paste(img, T_KICK, W / 2, H * 0.30 - 40 * W / 1920, ease_out((t - 0.3) / 0.5))
            p1 = ease_out((t - 0.45) / 0.5)
            paste(img, T_TITLE1, W / 2, H * 0.44 + (1 - p1) * 60 * W / 1920, p1)
            p2 = ease_out((t - 0.75) / 0.6)
            sc_title = T_TITLE2
            paste(img, sc_title, W / 2, H * 0.60 + (1 - p2) * 80 * W / 1920, p2, clip_frac=ease_io((t - 0.75) / 0.8))
            draw_lines(img, int(H * 0.74), (t - 1.0) / 0.6, half=0.22)
            flag_bar(img, int(H * 0.80), 0, 1)  # placeholder (prog 0 = nothing)
            if t > dur - 0.35:  # exit flash
                f = ease_io((t - (dur - 0.35)) / 0.35)
                img = img * (1 - f) + 255 * f
        if kind == 'end':
            particles(img, gt, 1.0)
            p = ease_out((t - 0.3) / 0.7)
            paste(img, T_END1, W / 2, H * 0.42 + (1 - p) * 60 * W / 1920, p, clip_frac=ease_io((t - 0.3) / 0.9))
            draw_lines(img, int(H * 0.56), (t - 0.8) / 0.6, half=0.2)
            paste(img, T_END2, W / 2, H * 0.64, ease_out((t - 1.1) / 0.6))
            paste(img, T_END3, W / 2, H * 0.74, ease_out((t - 1.5) / 0.6))
            if t > dur - 0.8:
                img *= 1 - ease_io((t - (dur - 0.8)) / 0.8)
        # chapter lower third (active for 3.2s after chapter start)
        for mb, num, name, sub in chapter_marks:
            ct = gt - mb * B
            if 0 <= ct < 3.4:
                out_a = 1 - ease_io((ct - 2.9) / 0.5)
                tn, tname, tsub = CH[num]
                rx = W - int(W * 0.06)
                by = int(H * 0.78)
                # gold block wipe
                pad = 30 * W / 1920
                num_w = tn.shape[1] - 2 * pad
                name_w = tname.shape[1] - 2 * pad
                num_r = rx - int(W * 0.02)
                name_r = num_r - num_w - int(W * 0.018)
                panel = int(W * 0.02) + num_w + int(W * 0.018) + max(name_w, tsub.shape[1] - 2 * pad) + int(W * 0.03)
                bw = int(panel * ease_out(ct / 0.45))
                if bw > 0 and out_a > 0:
                    ov = img.copy()
                    cv2.rectangle(ov, (rx - bw, by - int(H * 0.075)), (rx, by + int(H * 0.075)), (12, 12, 14), -1)
                    img = img * (1 - 0.72 * out_a) + ov * 0.72 * out_a
                    cv2.rectangle(img, (rx - int(6 * W / 1920), by - int(H * 0.075)), (rx, by + int(H * 0.075)), GOLD, -1)
                flag_bar(img, by + int(H * 0.075), ct / 0.6 if out_a > 0.01 else 0, max(1, int(4 * W / 1920)))
                paste(img, tn, num_r - num_w / 2, by - int(H * 0.012), out_a * ease_out((ct - 0.2) / 0.4))
                paste(img, tname, name_r - name_w / 2, by - int(H * 0.022), out_a, clip_frac=ease_io((ct - 0.3) / 0.5))
                sub_w = tsub.shape[1] - 2 * pad
                paste(img, tsub, name_r - sub_w / 2, by + int(H * 0.042), out_a * ease_out((ct - 0.6) / 0.5))
        # cinematic letterbox for highlight section
        target = 1.0 if kind in ('c', 'hero') else 0.0
        bars += (target - bars) * 0.15
        bh = int(H * 0.06 * bars)
        if bh > 0:
            img[:bh] = 0; img[H - bh:] = 0
        # grain
        if frame_no % 2 == 0:
            grain = np.random.normal(0, 4, (H // 2, W // 2, 1)).astype(np.float32)
            grain = cv2.resize(grain, (W, H))[..., None]
        img = img + grain
        enc.stdin.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
        frame_no += 1
    beat_cursor += beats
    print(f'clip {ci+1}/{len(clips)} {kind} src={s:.1f} t0={t0:.2f}', flush=True)

enc.stdin.close(); enc.wait()
json.dump({'bpm': BPM, 'total': frame_no / FPS, 'events': events, 'chapters': [m[0] * B for m in chapter_marks],
           'outro': outro_beat * B, 'hero': sum(c[1] for c in intro) * B, 'title': sum(c[1] for c in intro + hero) * B},
          open(OUT + '.timeline.json', 'w'), indent=1)
print('done', frame_no / FPS)
