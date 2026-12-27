import math
import random
import time

# Un jaguar en ASCII qui galope, uniquement avec la bibliotheque standard.
#
#   python jaguar_ASCI.py            ouvre la fenetre (echap pour quitter)
#
# Comment ca marche :
#   1. un squelette anime donne la pose, chaque membre est un nuage de points autour de ses os
#   2. a chaque image on projette les points et on garde le plus proche (z-buffer)
#   3. chaque groupe de 2x4 points devient un caractere, avec sa couleur

COLS, ROWS = 220, 52     # taille de l'image en caracteres
SX, SY = 2, 4            # points par caractere (largeur, hauteur)
HALF = 1.66              # demi-largeur visible
CENTER = (-0.10, 0.61)
STEPS = 48               # images par foulee, calculees une seule fois
PERIOD = 0.96            # duree d'une foulee en secondes
SPEED = 4.0              # distance parcourue en une foulee
AMBIENT = 0.70
RAMP = " .'`:;-~=+*xo%#&8@"
LIGHT = (-0.45, 0.70, -0.56)      # lumiere principale : en haut a gauche, devant
FILL = (0.75, -0.25, -0.45)       # lumiere d'appoint, a droite
TICK = 1                          # ms entre deux images (le plus vite possible)


# ---------- petits outils ----------
def normalize(v):
    m = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / m for c in v)


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def smooth(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def rgb(*c):
    return (c[0] / 255, c[1] / 255, c[2] / 255)


# ---------- couleurs ----------
COAT, BACK = rgb(250, 160, 50), rgb(226, 124, 34)      # pelage, plus fonce sur le dos
BELLY = rgb(255, 226, 176)
ROSETTE = rgb(190, 84, 20)                             # interieur des rosettes
SPOT = rgb(104, 46, 20)
EYE = rgb(70, 255, 160)
GOLD = rgb(255, 190, 90)
# les seules couleurs affichees : chaque matiere en quelques nuances
PALETTE = [tuple(min(255, int(255 * v * k)) for v in c) for c, tones in (
    (COAT, (0.32, 0.48, 0.70, 0.90, 1.10, 1.35)), (BELLY, (0.45, 0.65, 0.85, 1.05)), (ROSETTE, (0.70, 1.00, 1.30)),
    (SPOT, (0.55, 0.85, 1.20)), (EYE, (0.60, 1.00))) for k in tones]
NEAREST = {}


def nearest(c):
    # la couleur de la palette la plus proche (calculee une seule fois)
    key = tuple(min(255, int(v * 255)) // 12 for v in c)
    if key not in NEAREST:
        NEAREST[key] = min(PALETTE, key=lambda p: sum((a - 12 * b - 6) ** 2 for a, b in zip(p, key)))
    return NEAREST[key]


# ---------- le galop ----------
HEIGHT = 0.73            # hauteur moyenne du corps
# trajet d'un pied sur une foulee : (phase depuis le poser, x, y, angle du metapode, angle des doigts)
FRONT_PATH = [(0.00, 0.40, 0.03, 106, 0), (0.10, 0.00, 0.03, 90, 0), (0.20, -0.40, 0.03, 56, -28),
              (0.30, -0.62, 0.19, 14, -100), (0.46, -0.30, 0.34, -5, -130), (0.64, 0.20, 0.39, 45, -75),
              (0.81, 0.74, 0.38, 158, 5), (0.92, 0.66, 0.15, 140, 22)]
HIND_PATH = [(0.00, 0.44, 0.03, 124, 0), (0.11, 0.00, 0.03, 106, 0), (0.22, -0.44, 0.03, 56, -26),
             (0.33, -0.90, 0.25, 18, -85), (0.50, -0.60, 0.44, 30, -105), (0.68, 0.02, 0.36, 82, -55),
             (0.85, 0.54, 0.24, 132, 0), (0.94, 0.56, 0.10, 130, 20)]
LANDINGS = {"hind_far": 0.0, "hind_near": 0.10, "front_far": 0.45, "front_near": 0.56}
# axe du corps, de la croupe au cou : (x, y, rayon)
STRETCHED = [(-0.84, 0.05, 0.03), (-0.79, 0.055, 0.120), (-0.62, 0.05, 0.198), (-0.33, 0.035, 0.158),
             (0.00, 0.005, 0.168), (0.32, -0.03, 0.238), (0.56, 0.01, 0.232),
             (0.75, 0.085, 0.178), (0.92, 0.14, 0.146), (1.04, 0.17, 0.128)]
GATHERED = [(-0.58, -0.13, 0.03), (-0.565, -0.09, 0.120), (-0.45, 0.01, 0.212), (-0.22, 0.135, 0.180),
            (0.04, 0.130, 0.186), (0.28, 0.03, 0.246), (0.48, 0.02, 0.236),
            (0.66, 0.085, 0.182), (0.83, 0.13, 0.148), (0.95, 0.16, 0.128)]


def cycle(keys, p):
    # courbe douce et periodique ; les 3 premieres cles sont l'appui : le pied recule a la vitesse du sol
    p %= 1.0
    n = len(keys)
    i = max(k for k in range(n) if keys[k][0] <= p)

    def key(j):
        return keys[j % n][0] + j // n, keys[j % n][1:]

    (t0, a), (t1, b), (t2, c), (t3, d) = key(i - 1), key(i), key(i + 1), key(i + 2)
    h = t2 - t1
    s = (p - t1) / h
    out = []
    for k in range(4):
        m1 = (c[k] - a[k]) / (t2 - t0) * h
        m2 = (d[k] - b[k]) / (t3 - t1) * h
        if k < 2:
            ground = (-SPEED, 0.0)[k] * h
            m1 = ground if i < 3 else m1
            m2 = ground if (i + 1) % n < 3 else m2
        out.append((2 * s ** 3 - 3 * s * s + 1) * b[k] + (s ** 3 - 2 * s * s + s) * m1
                   + (3 * s * s - 2 * s ** 3) * c[k] + (s ** 3 - s * s) * m2)
    return out[0], out[1], math.radians(out[2]), math.radians(out[3])


def bend(root, foot, upper, lower, side):
    # deux os entre root et foot ; side choisit de quel cote l'articulation plie
    dx, dy = foot[0] - root[0], foot[1] - root[1]
    far = math.hypot(dx, dy)
    d = min(max(far, abs(upper - lower) + 0.03), (upper + lower) * 0.992)
    ux, uy = dx / far, dy / far
    a = (upper * upper - lower * lower + d * d) / (2 * d)
    h = side * math.sqrt(max(upper * upper - a * a, 0.0))
    return (root[0] + ux * a - uy * h, root[1] + uy * a + ux * h), (root[0] + ux * d, root[1] + uy * d)


def gather(p):
    # 1 = corps ramasse, 0 = corps etire
    a = math.tau * (p - 0.90)
    return 0.5 + 0.5 * math.cos(a + 0.32 * math.sin(a))


def pose(p):
    """Squelette a la phase p : les os de chaque membre (x, y, rayon), puis la tete (x, y, angle, oreilles)."""
    wave = math.cos(2 * math.tau * (p - 0.385))
    height = HEIGHT + 0.040 * wave
    surge = 0.035 * math.cos(math.tau * (p - 0.42))
    pitch = 0.105 * math.sin(math.tau * (p - 0.03)) + 0.020 * math.sin(2 * math.tau * (p - 0.10)) - 0.01
    cp, sp = math.cos(pitch), math.sin(pitch)

    def place(x, y):
        return surge + x * cp - y * sp, height + x * sp + y * cp

    # la tete garde le regard droit devant : elle suit le corps avec un peu de retard
    late = p - 0.06
    hx = 1.13 + 0.022 * math.cos(math.tau * (late - 0.42))
    hy = 0.935 + 0.016 * math.cos(2 * math.tau * (late - 0.385)) + 0.020 * math.sin(math.tau * (late - 0.03))
    nod = -0.09 + 0.045 * math.sin(math.tau * (late - 0.10)) - 0.020 * math.cos(2 * math.tau * (late - 0.385))
    ears = 0.20 + 0.13 * math.sin(2 * math.tau * (late - 0.12)) + 0.07 * math.sin(math.tau * late)

    trunk = []
    for i, (a, b) in enumerate(zip(STRETCHED, GATHERED)):
        x, y, r = mix(a, b, gather(p - 0.010 * i + 0.020))        # la detente remonte le dos comme une vague
        x, y = place(x, y)
        calm = max(0.0, (i - 6) / 3)
        trunk.append((x + (hx - 0.09 - x) * calm, y + (hy - 0.025 - y) * calm, r))
    bones = {"trunk": trunk}

    for name, landing in LANDINGS.items():
        front = name.startswith("front")
        x, y, a, toe = cycle(FRONT_PATH if front else HIND_PATH, p - landing)
        if front:
            swing = x * 0.17                                       # l'omoplate glisse avec la patte
            root, joint = place(0.47 - swing * 0.4, 0.13), place(0.53 + swing, -0.09 + 0.05 * max(x, 0))
            ball, long, upper, lower, side = (0.53 + x, y), 0.135, 0.29, 0.32, -1
        else:
            bx, by = mix((-0.60, 0.04), (-0.44, -0.02), gather(p))
            root, joint = place(bx + 0.02, by + 0.10), place(bx, by)
            ball, long, upper, lower, side = (-0.52 + x, y), 0.23, 0.33, 0.34, 1
        ankle = (ball[0] + long * math.cos(a), ball[1] + long * math.sin(a))
        knee, fixed = bend(joint, ankle, upper, lower, side)
        ball = (ball[0] + fixed[0] - ankle[0], ball[1] + fixed[1] - ankle[1])
        tip = (ball[0] + 0.09 * math.cos(toe), ball[1] + 0.09 * math.sin(toe))
        # le haut du membre prolonge l'os, sinon la cuisse se plisse quand elle se plie
        far = math.hypot(joint[0] - knee[0], joint[1] - knee[1])
        root = mix((joint[0] + (joint[0] - knee[0]) / far * 0.12, joint[1] + (joint[1] - knee[1]) / far * 0.12), root, 0.25)
        if front:
            bones[name] = [(*root, 0.05), (*joint, 0.135), (*mix(joint, knee, 0.6), 0.105), (*knee, 0.080),
                           (*mix(knee, fixed, 0.4), 0.064), (*fixed, 0.048), (*ball, 0.056), (*tip, 0.042)]
        else:
            bones[name] = [(*root, 0.06), (*joint, 0.170), (*mix(joint, knee, 0.5), 0.150), (*knee, 0.092),
                           (*mix(knee, fixed, 0.45), 0.074), (*fixed, 0.050), (*ball, 0.056), (*tip, 0.042)]

    # la queue sert de balancier : chaque segment repond apres le precedent
    x, y = place(*mix((-0.73, 0.14), (-0.53, 0.0), gather(p + 0.02)))
    tail = [(x + 0.08, y, 0.05)]
    for i in range(8):
        tail.append((x, y, 0.050 - 0.0018 * i))
        a = math.pi + 0.40 - 0.115 * i - 0.6 * pitch + (0.16 + 0.040 * i) * math.sin(math.tau * p + 0.9 - 0.62 * i)
        x, y = x + 0.125 * math.cos(a), y + 0.125 * math.sin(a)
    tail.append((x, y, 0.012))
    bones["tail"] = tail
    return bones, (hx, hy, nod, ears)


# ---------- le pelage ----------
SKIN = {}                # nom du membre -> (tranches, points par tranche, couleur de chaque point)
# longueur, tranches, points par tranche, profondeur en haut et en bas du membre (petit = pres de nous)
SHAPES = {"trunk": (1.95, 150, 42, 0.0, 0.0), "tail": (1.15, 95, 10, 0.05, 0.05),
          "front_far": (0.95, 95, 23, 0.25, 0.35), "hind_far": (1.12, 105, 27, 0.25, 0.35),
          "front_near": (0.95, 95, 23, -0.05, -0.30), "hind_near": (1.12, 105, 27, -0.02, -0.30)}


def scatter(rnd, length, height, gap):
    # taches espacees regulierement mais sans alignement ; gap(s) donne l'ecart voulu
    found = []
    for _ in range(4000):
        s, v = rnd.uniform(0, length), rnd.uniform(-height, height)
        need = gap(s)
        if all(math.hypot(s - a, v - b) > (need + c) / 2 for a, b, c, _ in found):
            found.append((s, v, need, rnd.uniform(0, math.tau)))
    return found


def fur(s, v, spots, base):
    # couleur du pelage : grande tache = rosette (anneau ouvert), petite tache = pleine
    for a, b, gap, turn in spots:
        dx, dy = s - a, v - b
        d = math.hypot(dx, dy) / gap
        if gap < 0.17:
            if d < 0.29:
                return SPOT
        elif d < 0.46:
            if d > 0.25 and math.cos(3 * math.atan2(dy, dx) + turn) < 0.75:
                return SPOT
            if d < 0.36:
                return ROSETTE
    return base


def build_skin():
    for name, keys in pose(0.33)[0].items():
        length, rings, count = SHAPES[name][:3]
        rnd = random.Random(name)
        if name == "trunk":
            def gap(s):
                return 0.115 + 0.090 * smooth(0.10, 0.35, s) * (1 - smooth(1.05, 1.40, s))
        else:
            def gap(s):
                return 0.190 - 0.080 * smooth(0.14, 0.80, s / length)
        rows = tube(keys, rings)
        spots = [] if name == "tail" else scatter(rnd, length, max(r[2] for r in rows), gap)
        colors = []
        for i, row in enumerate(rows):
            s = length * i / (rings - 1)
            near = [spot for spot in spots if abs(s - spot[0]) < spot[2] * 0.5]
            for j in range(count):
                v = math.cos(math.pi * (j + 0.5) / count)          # 1 = le dos, -1 = le ventre
                base = mix(COAT, BACK, smooth(0.3, 1.0, v))
                if name in ("trunk", "tail"):
                    base = mix(base, BELLY, smooth(0.45, 0.70, -v))
                c = fur(s, v * row[2], near, base) if abs(v) < 0.94 else base      # le bord reste clair
                if name == "tail" and (s > 1.03 or (s > 0.35 and math.sin((s - 0.35) * 45) > 0.35)):
                    c = SPOT                                       # anneaux puis bout noir
                colors.append(c)
        SKIN[name] = (rings, count, colors)


# ---------- la tete ----------
# profil : crane rond, museau court et carre ; le relief vient du contour, comme pour le coeur
PROFILE = [(-0.170, 0.005), (-0.132, 0.078), (-0.064, 0.120), (0.006, 0.130), (0.066, 0.116), (0.112, 0.088), (0.160, 0.068),
           (0.206, 0.052), (0.238, 0.034), (0.250, 0.008), (0.240, -0.018), (0.250, -0.046), (0.242, -0.074),
           (0.226, -0.088), (0.226, -0.114), (0.200, -0.134), (0.140, -0.136), (0.070, -0.146),
           (0.000, -0.150), (-0.080, -0.130), (-0.150, -0.075)]
MOUTH = ((0.236, -0.082), (0.196, -0.090), (0.156, -0.084), (0.130, -0.064))
TEAR = ((0.134, 0.022), (0.152, 0.004), (0.160, -0.016))
FACE_SPOTS = ((-0.105, 0.045), (-0.060, -0.010), (-0.020, 0.055), (0.030, 0.095), (0.020, -0.005), (-0.095, -0.060),
              (-0.025, -0.075), (0.050, -0.055), (0.095, -0.020))
HEAD_SIZE = 1.46
THICK = 0.16
HEAD = []                # points de la tete : (x, y, z, normale, couleur, oreille)


def make_outline(count=5):
    # courbe fermee qui passe par tous les points du profil
    n, out = len(PROFILE), []
    for i in range(n):
        p0, p1, p2, p3 = (PROFILE[(i + k) % n] for k in (-1, 0, 1, 2))
        for j in range(count):
            t = j / count
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


OUTLINE = make_outline()


def cross(level, axis):
    # ou la ligne (y = level si axis = 1, x = level si axis = 0) coupe le contour
    found = []
    for a, b in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
        if (a[axis] > level) != (b[axis] > level):
            share = (level - a[axis]) / (b[axis] - a[axis])
            found.append(a[1 - axis] + share * (b[1 - axis] - a[1 - axis]))
    return sorted(found)


def depth(x, y):
    near = [abs(x - v) for v in cross(y, 1)] + [abs(y - v) for v in cross(x, 0)]
    return THICK * math.sqrt(min(1.0, min(near, default=0.0) / 0.12))      # bombe au milieu, plat sur les bords


def oval(x, y, cx, cy, rx, ry, tilt=0.0):
    # moins de 1 : dans l'ovale
    ct, st = math.cos(tilt), math.sin(tilt)
    dx, dy = x - cx, y - cy
    return math.hypot((dx * ct + dy * st) / rx, (dy * ct - dx * st) / ry)


def near_line(x, y, points):
    best = 9.0
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        dx, dy = bx - ax, by - ay
        t = min(max(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0.0), 1.0)
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best


def face(x, y):
    # couleur du visage au point (x, y)
    eye = oval(x, y, 0.108, 0.038, 0.040, 0.0215, -0.42)
    if eye < 1:
        return EYE
    if eye < 1.45 or oval(x, y, 0.240, 0.012, 0.030, 0.026, -0.5) < 1:
        return SPOT                                                # tour de l'oeil, truffe
    if near_line(x, y, MOUTH) < 0.011 or near_line(x, y, TEAR) < 0.009:
        return SPOT
    if any(math.hypot(x - a, y - b) < 0.015 for a, b in FACE_SPOTS):
        return SPOT
    if oval(x, y, 0.206, -0.044, 0.060, 0.044) < 1 or y < -0.096:
        return BELLY                                               # babines, menton
    return mix(COAT, BACK, smooth(0.04, 0.12, y))


def build_head():
    step = 0.0062
    for j in range(-27, 35):
        y = j * step
        edges = cross(y, 1)
        for i in range(-30, 45):
            x = i * step
            if sum(v > x for v in edges) % 2:
                dx = (depth(x + 0.01, y) - depth(x - 0.01, y)) / 0.02
                dy = (depth(x, y + 0.01) - depth(x, y - 0.01)) / 0.02
                HEAD.append((x, y, -0.04 - depth(x, y), normalize((-dx, -dy, -1.0)), face(x, y), 0))
            for cx, cy, z in ((-0.062, 0.130, -0.06), (0.000, 0.128, 0.20)):     # l'oreille proche, puis l'autre
                d = oval(x, y, cx, cy, 0.044, 0.060, 0.22)
                if d < 1:
                    c = SPOT if oval(x, y, cx + 0.004, cy + 0.004, 0.022, 0.034, 0.22) < 1 else COAT
                    HEAD.append((x, y, z, normalize((x - cx, y - cy, -0.04)), c, 1))


def init():
    if not HEAD:
        build_skin()
        build_head()


# ---------- dessin ----------
ZB = []
CB = []
SW, SH = COLS * SX, ROWS * SY
OFFS = (0, 1, 2, SW, SW + 1, SW + 2, 2 * SW, 2 * SW + 1, 2 * SW + 2)
UX, UY = SW / 2 / HALF, SW / 2 / HALF * 0.517 * SY / SX            # points par unite (un caractere est haut et etroit)


def put(x, y, z, c, k):
    # un point = petit carre 3x3, le plus proche gagne
    px = int(SW / 2 + (x - CENTER[0]) * UX)
    py = int(SH / 2 - (y - CENTER[1]) * UY)
    if 1 <= px < SW - 1 and 1 <= py < SH - 1:
        i = (py - 1) * SW + px - 1
        c = (c[0] * k, c[1] * k, c[2] * k)
        for o in OFFS:
            if z < ZB[i + o]:
                ZB[i + o] = z
                CB[i + o] = c


def tube(keys, rings):
    # centre, rayon et direction de chaque tranche, le long d'une courbe douce
    keys = [keys[0]] + keys + [keys[-1]]
    spans = len(keys) - 3
    rows = []
    for i in range(rings):
        u = spans * i / (rings - 1)
        k = min(int(u), spans - 1)
        t = u - k
        w = (-0.5 * t + t * t - 0.5 * t ** 3, 1 - 2.5 * t * t + 1.5 * t ** 3, 0.5 * t + 2 * t * t - 1.5 * t ** 3, 0.5 * (t ** 3 - t * t))
        rows.append([sum(w[n] * keys[k + n][c] for n in range(4)) for c in range(3)])
    out = []
    for i, (x, y, r) in enumerate(rows):
        a, b = rows[max(i - 1, 0)], rows[min(i + 1, rings - 1)]
        size = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        out.append((x, y, max(r, 0.005), (b[0] - a[0]) / size, (b[1] - a[1]) / size))
    return out


def scene(p):
    global ZB, CB
    ZB = [1e9] * (SW * SH)
    CB = [None] * (SW * SH)
    lx, ly, lz = normalize(LIGHT)
    fx, fy, fz = normalize(FILL)

    def shade(nx, ny, nz):
        # lumiere, appoint, et un lisere clair sur les bords pour detacher la silhouette
        return (AMBIENT + 0.42 * max(0.0, nx * lx + ny * ly + nz * lz) + 0.16 * max(0.0, nx * fx + ny * fy + nz * fz)
                + 0.45 * (1 + nz) ** 3)

    bones, (hx, hy, nod, ears) = pose(p)

    # corps, pattes et queue : des points tout autour des os, du cote qu'on voit
    for name, keys in bones.items():
        rings, count, colors = SKIN[name]
        top, low = SHAPES[name][3:]
        tone = 0.50 if name.endswith("far") else 1.0               # les pattes du fond sont dans l'ombre
        circle = [(math.cos(math.pi * (j + 0.5) / count), math.sin(math.pi * (j + 0.5) / count)) for j in range(count)]
        n = 0
        for i, (x, y, r, tx, ty) in enumerate(tube(keys, rings)):
            z = top + (low - top) * smooth(0.10, 0.50, i / rings)
            for c, s in circle:
                put(x - ty * c * r, y + tx * c * r, z - 0.7 * s * r, colors[n], shade(-ty * c, tx * c, -s) * tone)
                n += 1

    # la tete tourne autour du cou, les oreilles se couchent au vent
    ca, sa = math.cos(nod), math.sin(nod)
    ce, se = math.cos(ears), math.sin(ears)
    for x, y, z, normal, c, is_ear in HEAD:
        if is_ear:
            dx, dy = x + 0.030, y - 0.085
            x, y = -0.030 + dx * ce - dy * se, 0.085 + dx * se + dy * ce
        k = 1.0 if c is EYE else shade(*normal) * (0.5 if z > 0 else 1.0)
        put(hx + (x * ca - y * sa) * HEAD_SIZE, hy + (x * sa + y * ca) * HEAD_SIZE, z, c, k)


# ---------- points -> caracteres ----------
def to_cells():
    colors, values, cover, depths = [], [], [], []
    for cy in range(ROWS):
        for cx in range(COLS):
            base = cy * SY * SW + cx * SX
            spots = [base + j * SW + i for j in range(SY) for i in range(SX)]
            found = [CB[k] for k in spots if CB[k]]
            depths.append(min(ZB[k] for k in spots))
            n = len(found)
            if n == 0:
                colors.append(None)
                values.append(0.0)
                cover.append(0.0)
                continue
            r, g, b = (sum(c[i] for c in found) / n for i in range(3))
            k = n / (SX * SY)
            colors.append((r, g, b))
            cover.append(k)
            values.append(min(1.0, (0.65 * max(r, g, b) + 0.35 * (0.3 * r + 0.59 * g + 0.11 * b)) * k * 0.96))

    def value_at(x, y):
        return values[min(max(y, 0), ROWS - 1) * COLS + min(max(x, 0), COLS - 1)]

    grid = []
    for cy in range(ROWS):
        row = []
        for cx in range(COLS):
            i = cy * COLS + cx
            col = colors[i]
            if col is None:
                row.append((" ", (0, 0, 0)))
                continue
            gx = value_at(cx + 1, cy) - value_at(cx - 1, cy)
            gy = (value_at(cx, cy + 1) - value_at(cx, cy - 1)) * 0.5
            if math.hypot(gx, gy) > 0.45 and cover[i] > 0.15:
                a = math.atan2(gy, gx) % math.pi              # contour : caractere dans le sens du bord
                if a < 0.39 or a > 2.75:
                    ch = "|"
                elif a < 1.18:
                    ch = "/"
                elif a < 1.96:
                    ch = "-"
                else:
                    ch = "\\"
            else:
                idx = int(values[i] ** 1.25 * (len(RAMP) - 0.01) + 0.3 * ((cx * 7 + cy * 13) % 5 / 5 - 0.5))
                low = 5 if cover[i] > 0.85 else 1
                ch = RAMP[max(min(idx, len(RAMP) - 1), low)]
            # contour sombre sur ce qui est derriere un voisin plus proche : chaque patte se detache
            gap = 0.0
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < COLS and 0 <= ny < ROWS:
                    gap = max(gap, depths[i] - depths[ny * COLS + nx])
            edge = 0.40 if gap > 0.16 else 1.0
            row.append((ch, nearest([v * 1.1 * edge for v in col])))
        grid.append(row)
    return grid


def frame(p):
    init()
    scene(p)
    return to_cells()


def group(grid):
    # un seul texte par couleur : {couleur: texte de toute l'image}
    texts = {}
    for y, row in enumerate(grid):
        for x, (ch, fg) in enumerate(row):
            if ch != " ":
                texts.setdefault(fg, [[" "] * COLS for _ in range(ROWS)])[y][x] = ch
    return {fg: "\n".join("".join(line).rstrip() for line in lines).rstrip() for fg, lines in sorted(texts.items())}


# ---------- la fenetre ----------
def hexa(c):
    return "#%02x%02x%02x" % tuple(min(255, max(0, int(v))) for v in c)


def play():
    import tkinter as tk
    from tkinter import font as tkfont

    init()
    root = tk.Tk()
    root.title("Jaguar")
    root.geometry("1400x700")
    root.configure(bg="black")
    canvas = tk.Canvas(root, bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    images = []                                                    # la foulee, une image de plus a chaque tour
    state = {"size": None, "head": 0.0, "last": time.perf_counter(), "shown": -1}

    def build(w, h):
        # une seule fois par taille de fenetre
        name = next((f for f in ("Consolas", "Menlo") if f in tkfont.families()), "Courier New")
        size = 4
        font = tkfont.Font(family=name, size=-size, weight="bold")
        while font.measure("0" * COLS) <= w and font.metrics("linespace") * ROWS <= h:
            size += 1
            font.configure(size=-size)
        font.configure(size=-max(4, size - 1))
        wide, high = font.measure("0" * COLS), font.metrics("linespace") * ROWS
        canvas.delete("all")
        ground = []
        for _ in range(34):
            letters = "".join(random.choice("-~=_.:") for _ in range(random.randint(3, 16)))
            near = random.random()                                 # 0 = au loin, 1 = devant
            item = canvas.create_text(-99, -99, text=letters, font=font, fill=hexa(255 * c * (0.42 - 0.22 * near) for c in GOLD))
            ground.append({"item": item, "x": random.uniform(-2, 2), "near": near})
        sparks = []
        for _ in range(32):
            item = canvas.create_text(-99, -99, text=random.choice("*+.'"), font=font, fill="black")
            sparks.append({"item": item, "age": 1.0, "life": 1.0, "x": 0.0, "y": 0.0, "vx": 0.0, "vy": 0.0})
        state.update(size=(w, h), font=font, corner=((w - wide) / 2, (h - high) / 2), unit=wide / 2 / HALF,
                     ground=ground, sparks=sparks, layers=[], shown=-1)

    def project(x, y):
        w, h = state["size"]
        return w / 2 + (x - CENTER[0]) * state["unit"], h / 2 - (y - CENTER[1]) * state["unit"]

    def show(index):
        # une seule commande par couleur
        layers, image = state["layers"], images[index]
        while len(layers) < len(image):
            layers.append(canvas.create_text(*state["corner"], anchor="nw", font=state["font"]))
        for item, (fg, text) in zip(layers, image.items()):
            canvas.itemconfigure(item, text=text, fill=hexa(fg))
        for item in layers[len(image):]:
            canvas.itemconfigure(item, text="")

    def move_ground(step):
        for trace in state["ground"]:
            trace["x"] -= step * (1 + 0.6 * trace["near"])         # ce qui est devant defile plus vite
            if trace["x"] < -2.2:
                trace["x"] += 4.2
            canvas.coords(trace["item"], *project(trace["x"], -0.04 - 0.16 * trace["near"]))

    def move_sparks(before, after, step, dt):
        # chaque patte qui se pose souleve des etincelles d'or
        for name, landing in LANDINGS.items():
            if math.floor(after - landing) > math.floor(before - landing):
                for spark in sorted(state["sparks"], key=lambda s: s["life"] - s["age"])[:6]:
                    spark.update(age=0.0, life=random.uniform(0.3, 0.8), x=random.uniform(-0.05, 0.08) + (0.93 if "front" in name else -0.08),
                                 y=0.02, vx=random.uniform(0.4, 1.9), vy=random.uniform(0.2, 1.0))
        for spark in state["sparks"]:
            if spark["age"] >= spark["life"]:
                canvas.coords(spark["item"], -99, -99)
                continue
            spark["age"] += dt
            spark["x"] += spark["vx"] * dt - step
            spark["y"] = max(0.0, spark["y"] + spark["vy"] * dt)
            spark["vy"] -= 1.6 * dt
            fade = max(0.0, 1 - spark["age"] / spark["life"])
            canvas.coords(spark["item"], *project(spark["x"], spark["y"]))
            canvas.itemconfigure(spark["item"], fill=hexa(255 * c * fade for c in GOLD))

    def tick():
        w, h = canvas.winfo_width(), canvas.winfo_height()
        now = time.perf_counter()
        dt, state["last"] = min(now - state["last"], 0.1), now
        if w > 50 and h > 50:
            if state["size"] != (w, h):
                build(w, h)
            before = state["head"]
            if len(images) < STEPS:
                # premiere foulee au ralenti : chaque image est calculee puis gardee
                images.append(group(frame(len(images) / STEPS)))
                state["head"] = (len(images) - 1) / STEPS
            else:
                state["head"] += dt / PERIOD
            index = int(state["head"] * STEPS + 1e-6) % STEPS
            if index != state["shown"]:
                state["shown"] = index
                show(index)
            step = (state["head"] - before) * SPEED
            move_ground(step)
            move_sparks(before, state["head"], step, dt)
        root.after(TICK, tick)

    root.bind("<Escape>", lambda event: root.destroy())
    root.after(50, tick)
    root.mainloop()


if __name__ == "__main__":
    play()
